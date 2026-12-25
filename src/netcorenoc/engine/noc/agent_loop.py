"""The agent loop: routing, the climb, heartbeats and runs (ADR #467).

Every few seconds, off the ingest path (#454): read on a reader what is due, take ``store.lock``
once to act on it — re-reading each case under it, since a person may have acted in between — and
then start the runs that are ready, each in a task of its own with nothing held across its I/O:

* a **queued** case with no agent goes to an entry agent at the lowest tier its priority starts
  at — the one with the fewest live cases (ADR #523: Tier 1, or Tier 2 for a critical case);
* a case still with an agent past its escalation time **climbs** (`routing.escalate`): to the
  agent at the next tier, never past its priority's ceiling, then to the NOC team. So does one
  whose agent was paused or retired, and one that became critical while Tier 1 held it. A case a
  person took is theirs, and does not climb;
* an idle agent whose **heartbeat** has come is woken (`timer`);
* a run past its time limit is ended `timed_out`;
* a run its provider cut short (busy, rate-limited) or that ran out of turns is **resumed**
  (ADR #520): queued again on the same case, not before the pause the provider asked for, at most
  `MAX_RESUMES` times an hour — so a free tier's per-minute limit never leaves a case half worked.
  So is one the previous leader was running when it stopped (`resume_interrupted`, ADR #543);
* a **queued run** starts: a `webhook` agent is sent its signed wake-up and works over MCP until it
  reports the run finished; a `claude` or `openai` agent is run by the appliance (the runners are
  injected — they call this appliance's API in process, which this domain may not import).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from netcorenoc.crosscutting.sealing import secretbox
from netcorenoc.engine.noc import agents, routing, webhook
from netcorenoc.engine.noc.case_ops import SYSTEM
from netcorenoc.store.core.errors import STORAGE_ERRORS

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = [
    "LOOK_EVERY_S",
    "Outcome",
    "Runner",
    "agent_loop",
    "resume_interrupted",
    "start_ready",
    "stop_runs",
    "tick",
]

log = logging.getLogger("netcorenoc")

LOOK_EVERY_S = 5.0
#: ADR #520: how many times an hour one agent's runs on one case are resumed before a person or
#: the escalation clock must step in.
MAX_RESUMES = 3
#: ADR #543: how long after a takeover a run the previous leader was running starts again — the
#: new leader's loops are up by then.
TAKEOVER_RESUME_S = 5.0
#: ADR #543: a run the database's failover cut short starts again after this long; its outcome
#: waits up to `RECORD_PATIENCE_S` for a writable primary — a CNPG failover ends well inside it.
DB_RESUME_S = 10.0
RECORD_PATIENCE_S = 120.0
#: ADR #543: how long a stopping appliance waits for its cancelled runs to unwind.
STOP_WAIT_S = 5.0
#: HTTP statuses an SDK error may carry that mean "busy, try later" (529: Anthropic overloaded).
_BUSY = frozenset({429, 500, 502, 503, 504, 529})
#: SDK errors that mean "no answer at all" — the connection refused, reset or timed out (ADR #533).
_UNREACHABLE = frozenset({"APIConnectionError", "APITimeoutError"})


def _transient(exc: BaseException) -> bool:
    """Busy, or not reachable just now: worth a resume (ADR #520, #533)."""
    if getattr(exc, "status_code", None) in _BUSY:
        return True
    return isinstance(exc, OSError | TimeoutError) or type(exc).__name__ in _UNREACHABLE


@dataclass(frozen=True)
class Outcome:
    """How a run the appliance drove itself ended, and what it cost."""

    status: str  # succeeded | failed | timed_out
    summary: str = ""
    error: str = ""
    #: ADR #520: cut short by a busy provider or a turn limit — resume after this many seconds.
    resume_after: float | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cost_cents: float = 0.0
    #: ADR #537: how many of ``input_tokens`` the provider served from its prompt cache.
    cached_tokens: int = 0


#: Runs one appliance-run agent's run to its end (`api/agents/agent_runtime.py`,
#: `api/agents/agent_openai.py`).
Runner = Callable[[Mapping[str, Any], Mapping[str, Any]], Awaitable[Outcome]]
#: The adapters the appliance runs itself, and what a run says when its runner is missing.
IN_PROCESS: dict[str, str] = {
    "claude": "the Claude adapter is not installed",
    "openai": "the OpenAI-compatible adapter is not available",
}


def _climb_reason(
    case: Mapping[str, Any], everyone: Mapping[int, Mapping[str, Any]], at: float
) -> str | None:
    """Why a routed case should climb now, or None."""
    if str(case.get("owner_ref") or "").startswith("user:"):
        return None  # a person took it: it is theirs
    agent = everyone.get(int(case["agent_id"]))
    if agent is None:
        return "its agent left the NOC"
    if agent["status"] == "paused":
        return f"{agent['name']} is paused"
    start, _ceiling = routing.tiers_for(str(case["priority"]))
    if int(agent.get("tier") or 1) < start and routing.next_up(everyone, case)[0] is not None:
        # ADR #523: the case became critical while a lower tier held it — and someone above works
        # it. With nobody there, its holder keeps it (ADR #533): the people only when time is up.
        return f"it is {case['priority']}: Tier {start} and up work it"
    limit = agents.escalate_after(agent, str(case["priority"]))
    if at - float(case["assigned_at"]) > limit:
        return f"not concluded by {agent['name']} within {limit // 60} minutes"
    return None


async def tick(store: Store, *, now: Callable[[], float] = time.time) -> dict[str, int]:
    """Routing, the climb, heartbeats and run limits — one pass; how many of each it did."""
    counts = {"routed": 0, "escalated": 0, "woken": 0, "timed_out": 0}
    at = now()
    async with store.reading():
        everyone = {int(a["id"]): a for a in await store.noc_agents()}
        unrouted = await store.noc_cases_unrouted() if everyone else []
        routed = await store.noc_cases_routed()
        due = await store.noc_agents_heartbeat_due(at)
        overdue = await store.noc_agent_runs_overdue(at)
        loads = dict(await store.noc_agent_loads())
    climbing = [(c, why) for c in routed if (why := _climb_reason(c, everyone, at))]
    ready = routing.anyone_ready(everyone, loads)
    if not ((unrouted and ready) or climbing or due or overdue):
        return counts
    async with store.lock:
        at = now()
        for sid in unrouted:
            case = await store.noc_case(sid)
            if case is None or case["status"] != "queue" or case["agent_id"]:
                continue
            entry = routing.pick_entry(
                everyone,
                loads,
                int(case.get("tier") or 1),
                case.get("customer_id"),
                priority=str(case.get("priority") or "minor"),
            )
            if entry is None:
                continue
            await routing.assign(store, case, entry, SYSTEM, at, note="Routed from the queue.")
            loads[int(entry["id"])] = loads.get(int(entry["id"]), 0) + 1
            counts["routed"] += 1
        for row, why in climbing:
            case = await store.noc_case(int(row["situation_id"]))
            if case is None or case["agent_id"] != row["agent_id"] or case["with_people"]:
                continue
            await routing.escalate(store, case, everyone, SYSTEM, at, why=why, loads=loads)
            counts["escalated"] += 1
        for aid in due:
            await store.noc_wake(aid, "timer", None, "system", at)
            counts["woken"] += 1
        for run in overdue:
            if await store.noc_agent_run_finish(
                int(run["id"]), "timed_out", at, error="past the agent's time limit"
            ):
                await store.noc_agent_run_step(int(run["id"]), "error", "timeout", False, "", at)
                counts["timed_out"] += 1
        await store.commit()
    return counts


def _payload(run: Mapping[str, Any], agent: Mapping[str, Any], case: Any) -> dict[str, Any]:
    return {
        "event": "wake",
        "run_id": run["id"],
        "trigger": run["trigger"],
        "agent": {k: agent[k] for k in ("id", "name", "role", "tier")},
        "case": None
        if case is None
        else {
            "id": case["situation_id"],
            "status": case["status"],
            "priority": case["priority"],
            "title": case["title"],
        },
        "mcp_path": "/api/mcp",
        "finish_path": f"/api/noc/runs/{run['id']}/finish",
        "sent_at": time.time(),
    }


async def _wake_webhook(store: Store, run: Mapping[str, Any], agent: Mapping[str, Any]) -> None:
    config = json.loads(agent["adapter_config"])
    async with store.reading():
        sealed = await store.noc_agent_sealed(int(agent["id"]))
        case = await store.noc_case(int(run["situation_id"])) if run["situation_id"] else None
    key_sealed = (sealed or {}).get("webhook_key_sealed")
    if not key_sealed:
        delivery = webhook.Delivery(False, None, "the agent has no signing key: give it a new key")
    else:
        key = secretbox.current().open(f"noc-agent:{agent['id']}:webhook", key_sealed)["key"]
        delivery = await webhook.deliver(
            config["url"], key, _payload(run, agent, case), float(config.get("timeout_s", 10))
        )
    async with store.lock:
        at = time.time()
        await store.noc_agent_run_step(
            int(run["id"]), "wake", "webhook", delivery.ok, delivery.detail, at
        )
        if not delivery.ok:
            await store.noc_agent_run_finish(int(run["id"]), "failed", at, error=delivery.detail)
            await store.noc_set_agent_status(
                int(agent["id"]), "error", at, "system", reason=f"wake-up failed: {delivery.detail}"
            )
        await store.commit()


async def _run_in_process(
    store: Store, run: Mapping[str, Any], agent: Mapping[str, Any], runner: Runner
) -> None:
    try:
        outcome = await runner(run, agent)
    except STORAGE_ERRORS as exc:  # ADR #543: the database failing over under the run
        log.warning("agent %s run %s: the database went away (%s)", agent["id"], run["id"], exc)
        outcome = Outcome("failed", error=type(exc).__name__, resume_after=DB_RESUME_S)
    except Exception as exc:  # a failed run is recorded, never a stuck agent
        log.exception("agent %s run %s failed", agent["id"], run["id"])
        again = 60.0 if _transient(exc) else None
        outcome = Outcome("failed", error=type(exc).__name__, resume_after=again)
    pause, deadline = 1.0, time.monotonic() + RECORD_PATIENCE_S
    while True:  # ADR #543: left unrecorded, the run stayed `running` until its time limit
        try:
            return await _record(store, run, agent, outcome)
        except STORAGE_ERRORS as exc:
            if time.monotonic() + pause > deadline:
                log.warning("agent %s run %s: not recorded (%s)", agent["id"], run["id"], exc)
                return
            await asyncio.sleep(pause)
            pause = min(pause * 2, 8.0)
            async with store.lock:
                with contextlib.suppress(*STORAGE_ERRORS):
                    await store.rollback()  # replaces a lost connection


async def _record(
    store: Store, run: Mapping[str, Any], agent: Mapping[str, Any], outcome: Outcome
) -> None:
    async with store.lock:
        at = time.time()
        usage = (outcome.input_tokens, outcome.output_tokens, outcome.cost_cents)
        await store.noc_agent_run_finish(
            int(run["id"]),
            outcome.status,
            at,
            summary=outcome.summary,
            error=outcome.error,
            usage=usage,
            cached=outcome.cached_tokens,
        )
        spent = await store.noc_agent_spend(
            int(agent["id"]), outcome.cost_cents, time.strftime("%Y-%m", time.gmtime(at))
        )
        budget = int(agent["budget_month_cents"])
        if budget and spent >= budget:
            await store.noc_set_agent_status(
                int(agent["id"]), "paused", at, "system", reason="its monthly budget is spent"
            )
        elif outcome.resume_after is not None and run["situation_id"]:
            await _resume(store, run, agent, outcome.resume_after, at)
        await store.commit()


async def _resume(
    store: Store, run: Mapping[str, Any], agent: Mapping[str, Any], after: float, at: float
) -> bool:
    """ADR #520: queue the run's case again for its agent, after ``after`` seconds — while the case
    is live and it has not been resumed `MAX_RESUMES` times this hour. Whether a run was queued."""
    sid, aid = int(run["situation_id"]), int(agent["id"])
    case = await store.noc_case(sid)
    if case is None or str(case["status"]) in ("resolved", "closed"):
        return False
    if await store.noc_agent_resumes(aid, sid, at - 3600) >= MAX_RESUMES:
        note = f"not resumed: {MAX_RESUMES} resumptions this hour — escalation or a person next"
        await store.noc_agent_run_step(int(run["id"]), "error", "resume", False, note, at)
        return False
    queued = await store.noc_agent_resume(aid, sid, at + after, at)
    note = f"resumes in {after:.0f} s (run {queued})" if queued else "a queued run will resume it"
    await store.noc_agent_run_step(int(run["id"]), "wake", "resume", True, note, at)
    return queued is not None


async def resume_interrupted(store: Store, ended: list[dict[str, Any]], at: float) -> int:
    """ADR #543: resume on its case each run a takeover ended (`Store.end_interrupted`) — seen in
    the lab, a mention's run cut by the leader's pod going away was never answered. Under
    ``store.lock``, as `_resume` is; how many were queued again."""
    queued = 0
    for run in ended:
        agent = await store.noc_agent(int(run["agent_id"]))
        if agent is None or not run["situation_id"]:
            continue
        queued += await _resume(store, run, agent, TAKEOVER_RESUME_S, at)
    return queued


async def start_ready(
    store: Store,
    running: dict[int, asyncio.Task[None]],
    claude: Runner | None,
    openai: Runner | None = None,
) -> int:
    """Start every queued run whose agent is free; how many started."""
    runners = {"claude": claude, "openai": openai}
    async with store.reading():
        ready = await store.noc_agent_runs_ready()
        everyone = {int(a["id"]): a for a in await store.noc_agents()}
    started = 0
    for run in ready:
        agent = everyone.get(int(run["agent_id"]))
        if agent is None or int(run["id"]) in running:
            continue
        async with store.lock:
            at = time.time()
            adapter = str(agent["adapter"])
            if adapter in IN_PROCESS and runners.get(adapter) is None:
                await store.noc_agent_run_finish(
                    int(run["id"]), "failed", at, error=IN_PROCESS[adapter]
                )
                await store.commit()
                continue
            await store.noc_agent_run_start(int(run["id"]), at)
            await store.noc_agent_run_step(
                int(run["id"]), "wake", run["trigger"], True, agents.TRIGGERS[run["trigger"]], at
            )
            await store.commit()
        runner = runners.get(str(agent["adapter"]))
        work = (
            _run_in_process(store, run, agent, runner)
            if runner is not None
            else _wake_webhook(store, run, agent)
        )
        running[int(run["id"])] = asyncio.create_task(work)
        started += 1
    return started


async def agent_loop(
    store: Store, claude: Runner | None = None, openai: Runner | None = None
) -> None:
    """The supervised loop (a crash is the supervisor's to count and restart)."""
    running: dict[int, asyncio.Task[None]] = {}
    try:
        while True:
            await tick(store)
            await start_ready(store, running, claude, openai)
            for run_id in [r for r, task in running.items() if task.done()]:
                running.pop(run_id)
            await asyncio.sleep(LOOK_EVERY_S)
    except asyncio.CancelledError:
        await stop_runs(running)
        raise


async def stop_runs(running: Mapping[int, asyncio.Task[None]]) -> None:
    """ADR #543: the appliance is stopping — its pod deleted, an upgrade, a hand-over — so its
    runs end before the store closes under them. Left going, a run met the closed store, and one
    in the lab recorded that as its failure, so the leader after it never resumed the run and a
    person's mention went unanswered. Cancelled, a run stays `running` in the database; the next
    leader's takeover ends it and resumes it on its case. Only a stop does this: a loop the
    database's failover restarts leaves its runs going, and they record their own outcome."""
    live = [task for task in running.values() if not task.done()]
    for task in live:
        task.cancel()
    if live:
        await asyncio.wait(live, timeout=STOP_WAIT_S)

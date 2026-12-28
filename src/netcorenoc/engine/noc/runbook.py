"""Running a routine: on its own on a case, before the NOC is called, or as a tool (ADRs #463,
#492, #533).

The case loop sends a new case to `auto` when an enabled routine that runs on its own (one with a
`match`) matches its situation (`automation`). This loop picks every `auto` case up and walks the
routine; an agent or a lead runs one on demand (`advise`) — on a case, or with its inputs alone:

1. **The run's values** start as the case's (`ip`, `entity`, `vendor`) and the inputs, filled from
   their defaults where the caller gave none (`routine_eval.inputs`). Each step's answer adds its
   fields (``step.field``) and what the step saves; tests and texts read them (`routine_eval`).
2. **Each step's action runs outside the lock** (`stepact.py`, #454), on the host it names — the
   case's element by default — with the credentials of the run's customer only. A ``routine`` step
   walks another routine here, with the inputs it gives, under the same clock and customer, at
   most :data:`MAX_DEPTH` deep and never one already on the way: its result is the step's answer.
3. **Every step is recorded**: an `internal` event in the case feed (with a case), the trace, and
   an audit row (`noc.exec`) under whoever acted.
4. **The leaf**: the automation applies it under the lock, only while the case is still `auto` —
   `resolve`, `pending`, `queue`, and a `report` goes to the queue with its summary, for whoever
   takes the case. On demand nothing is applied: the leaf comes back as the answer — its
   ``result``, its ``summary`` filled with the run's values, and the values (`advise`).
5. **A run that outlives its routine's `timeout_s`** sends the case to the NOC queue, saying at
   which step it stopped; so does a run that fails, one whose conclusion could not be applied, and
   one a restart interrupted.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from netcorenoc.crosscutting.auditing import audit
from netcorenoc.engine.noc import case_ops, playbook, routine_eval
from netcorenoc.engine.noc.readings import told
from netcorenoc.engine.noc.routine_advice import advise
from netcorenoc.engine.noc.routine_walk import Loader, Run, base_values, walk
from netcorenoc.engine.noc.stepact import Lend, Use

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["Broker", "advise", "applies", "automation", "run_case", "run_loop"]

log = logging.getLogger("netcorenoc")

LOOK_EVERY_S = 2.0


@dataclass(frozen=True)
class Broker:
    """What a resolution needs from the broker, which this domain may not import (#459):
    ``close`` closes the situation — clearing its alarms when asked — inside the caller's
    transaction and says whether it closed; ``forget`` runs after the commit."""

    close: Callable[[int, bool, str], Awaitable[bool]]
    forget: Callable[[int], None]


def applies(row: Mapping[str, Any], facts: Mapping[str, Any]) -> bool:
    """ADR #492: a routine applies to a case when it is for the case's customer (or for every
    customer) and its match fits the situation (one with no match: any of its customer's)."""
    owner = row.get("organization_id")
    if owner is not None and owner != facts.get("organization_id"):
        return False
    return playbook.matches(json.loads(row["document"]), facts)


async def automation(store: Store, sid: int) -> bool:
    """The case loop's hook: does an enabled routine that runs on its own match this situation?"""
    return (await _choose(store, sid)) is not None


async def _choose(store: Store, sid: int) -> dict[str, Any] | None:
    facts = await store.noc_situation_facts(sid)
    # The store lists a customer's own routines before every customer's: the specific one wins.
    for row in await store.noc_playbooks(enabled_only=True):
        if playbook.runs_alone(json.loads(row["document"])) and applies(row, facts):
            return row
    return None


def _automation_loader(store: Store, parent: Mapping[str, Any], facts: Mapping[str, Any]) -> Loader:
    """What the automation may call: an enabled routine of the case's customer or every customer's,
    at or below the calling routine's tier."""

    async def load(routine_id: int) -> Mapping[str, Any] | None:
        async with store.reading():
            row = await store.noc_playbook(routine_id)
        owner = None if row is None else row["organization_id"]
        if row is None or not row["enabled"] or int(row["tier"]) > int(parent.get("tier", 1)):
            return None
        return row if owner in (None, facts.get("organization_id")) else None

    return load


async def run_case(
    store: Store,
    sid: int,
    broker: Broker,
    *,
    use: Use | None = None,
    lend: Lend | None = None,
    now: Callable[[], float] = time.time,
) -> str:
    """Walk the matching routine on one `auto` case; returns how the run ended."""
    async with store.lock:
        case = await store.noc_case(sid)
        if case is None or case["status"] != "auto":
            return "taken"
        chosen = await _choose(store, sid)
        if chosen is None:
            await case_ops.requeue(store, sid, "automation", now(), note="No playbook matches.")
            await store.commit()
            return "queue"
        run_id = await store.noc_run_start(int(chosen["id"]), int(chosen["version"]), sid, now())
        facts = await store.noc_situation_facts(sid)
        await store.commit()
    doc = json.loads(chosen["document"])
    facts = playbook.located(doc, facts)
    org = facts.get("organization_id")
    run = Run(
        sid,
        run_id,
        chosen,
        doc,
        facts,
        [],
        # Only the case's customer's credentials, or those that are no customer's (#533).
        customers=[int(org)] if org else [],
        use=use,
        lend=lend,
        stack=(int(chosen["id"]),),
    )
    run.load = _automation_loader(store, chosen, facts)
    try:
        base = base_values(facts)
        run.values = base | routine_eval.inputs(doc.get("inputs") or {}, {}, base)
        leaf = await walk(run, store, now)
    except routine_eval.InputError as exc:
        leaf = {"end": "queue", "note": f"Automated checks could not start: {exc}"}
    except Exception as exc:  # a failed run is the NOC's to finish, never a stuck case
        log.exception("playbook %s on case %s failed", chosen["id"], sid)
        leaf = {"end": "error", "why": type(exc).__name__}
    try:
        return await _finish(run, store, leaf, broker, now)
    except Exception:  # nor is a conclusion that could not be applied: left `auto`, it reruns
        log.exception("playbook %s could not conclude case %s", chosen["id"], sid)
        async with store.lock:
            await store.rollback()
            at = now()
            case = await store.noc_case(sid)
            if case is not None and case["status"] == "auto":
                note = "Automated checks could not apply their conclusion."
                await case_ops.requeue(store, sid, "automation", at, note=note)
            await store.noc_run_end(run.run_id, at, "error", "[]")
            await store.commit()
        return "error"


async def _finish(
    run: Run,
    store: Store,
    leaf: Mapping[str, Any],
    broker: Broker,
    now: Callable[[], float],
) -> str:
    assert run.sid is not None
    sid, actor, kind = run.sid, run.actor, str(leaf["end"])
    closed, measured = False, told(run.readings)
    async with store.lock:
        at = now()
        case = await store.noc_case(sid)
        if case is None or case["status"] != "auto":
            outcome = "taken"
        elif kind == "resolve":
            clear = bool(leaf.get("clear_alarms", False))
            await case_ops.resolve(
                store,
                case,
                actor,
                at,
                cause=str(leaf["cause"]),
                solution=str(leaf["solution"]),
                alarms_cleared=clear,
                admin=True,
                resolution="automation",
            )
            closed = await broker.close(sid, clear, actor.ref)
            outcome = "resolved"
        elif kind == "pending":
            done = await case_ops.auto_pend(
                store,
                case,
                actor,
                at,
                status=str(leaf["status"]),
                update=leaf["update"],
                wait_s=int(leaf.get("next_update_in_s", 3600)),
                note=f"{measured} {leaf.get('note', '')}".strip(),
            )
            outcome = "pending" if done else "queue"
        else:
            note = {
                "timeout": f"Automated checks timed out at “{leaf.get('at')}”.",
                "error": f"Automated checks failed ({leaf.get('why')}).",
                # ADR #533: what a routine found goes to whoever takes the case.
                "report": f"Automated checks found `{leaf.get('result')}`: {leaf.get('summary')}"
                + (f" Next: {leaf['recommend']}" if leaf.get("recommend") else ""),
            }.get(kind, str(leaf.get("note", "")))
            if kind != "report":  # which says its numbers in its own words
                note = f"{measured} {note}".strip()
            await case_ops.requeue(store, sid, "automation", at, note=note)
            outcome = kind if kind in ("timeout", "error") else "queue"
        trace = json.dumps(run.trace, separators=(",", ":"))[:60000]
        await store.noc_run_end(run.run_id, at, outcome, trace)
        await audit.write_event(
            store,
            ts=at,
            actor=actor.ref,
            role=None,
            source_ip=None,
            action="noc.playbook.run",
            outcome="ok",
            object_type="noc_case",
            object_id=str(sid),
            details={
                "playbook": run.chosen["id"],
                "version": run.chosen["version"],
                "outcome": outcome,
                "steps": len(run.trace),
            },
        )
        await store.commit()
    if closed:
        broker.forget(sid)
    return outcome


async def run_loop(
    store: Store, broker: Broker, use: Use | None = None, lend: Lend | None = None
) -> None:
    """The supervised loop: every `auto` case gets a run, one at a time per case."""
    async with store.lock:
        at = time.time()
        for sid, was_auto in (await store.noc_runs_abandoned(at)).items():
            if was_auto:
                note = "Interrupted by a restart."
                await case_ops.requeue(store, sid, "automation", at, note=note)
            else:
                text = "A restart interrupted the routine that was running: run it again."
                await case_ops.event(store, sid, text, at)
        await store.commit()
    running: dict[int, asyncio.Task[str]] = {}
    while True:
        async with store.reading():
            auto = await store.noc_cases_in("auto")
        for sid in auto:
            if sid not in running:
                running[sid] = asyncio.create_task(run_case(store, sid, broker, use=use, lend=lend))
        for sid in [s for s, task in running.items() if task.done()]:
            running.pop(sid)
        await asyncio.sleep(LOOK_EVERY_S)

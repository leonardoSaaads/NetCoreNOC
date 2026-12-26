"""Walking a routine's tree: its values, its steps, the routines it calls (ADRs #463, #492, #533).

Split from `runbook.py` at the 400-line guard: that module runs routines **on their own** — which
cases, when, and what their leaf does to the case; this one is the **walk** both it and a run asked
for share, and the answer an on-demand run gives (`advise`).

1. **The run's values** start as the case's (`ip`, `entity`, `vendor`) and the inputs, filled from
   their defaults where the caller gave none (`routine_eval.inputs`). Each step's answer adds its
   fields (``step.field``) and what the step saves; tests and texts read them (`routine_eval`).
2. **Each step's action runs outside the lock** (`stepact.py`, #454), on the host it names — the
   case's element by default — with the credentials of the run's customer only. A ``routine`` step
   walks another routine here, with the inputs it gives, under the same clock and customer, at
   most :data:`MAX_DEPTH` deep and never one already on the way: its result is the step's answer.
3. **Every step is recorded**: an `internal` event in the case feed (with a case), the trace, and
   an audit row (`noc.exec`) under whoever acted.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any

from netcorenoc.engine.noc import case_ops, commands, executor, routine_eval, stepact
from netcorenoc.engine.noc.case_ops import Actor

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["MAX_DEPTH", "ON_DEMAND_S", "Loader", "Run", "advise", "base_values", "walk"]

log = logging.getLogger("netcorenoc")

#: ADR #492: the longest a run asked for on demand may take — it answers the request that asked.
ON_DEMAND_S = 120
#: How much of each answer an on-demand run hands back to whoever asked (the feed has more).
ADVICE_EXCERPT = 1500
#: ADR #533: how deep routines may call routines.
MAX_DEPTH = 3
#: Loads a routine a `routine` step calls, or None when the caller may not call it.
Loader = Callable[[int], Awaitable[Mapping[str, Any] | None]]


@dataclass
class Run:
    sid: int | None
    run_id: int
    chosen: Mapping[str, Any]
    doc: Mapping[str, Any]
    facts: Mapping[str, Any]
    trace: list[dict[str, Any]]
    #: ADR #492: who asked for an on-demand run — the actor of its checks and its feed lines.
    invoker: Actor | None = None
    #: The automation stops when a person or an agent takes the case; a run asked for does not.
    watch: bool = True
    #: What each step's answer began with, handed back to whoever asked (never stored).
    seen: list[dict[str, Any]] | None = None
    #: ADR #533: the run's values, the customers whose credentials it may use, the routines on the
    #: way to this one, where to load the routines it calls, the step names' prefix, its clock.
    values: dict[str, str] = field(default_factory=dict)
    customers: Sequence[int] | None = None
    stack: tuple[int, ...] = ()
    load: Loader | None = None
    use: stepact.Use | None = None
    prefix: str = ""
    deadline: float = 0.0

    @property
    def actor(self) -> Actor:
        if self.invoker is not None:
            return self.invoker
        return Actor(
            f"playbook:{self.chosen['id']}", f"Routine “{self.chosen['name']}”", "agent", None
        )


def base_values(facts: Mapping[str, Any]) -> dict[str, str]:
    """The case's own values: the root alarm's element, its entity, its vendor."""
    return {k: str(facts[k]) for k in routine_eval.BUILT_IN if facts.get(k)}


async def _record(
    run: Run,
    store: Store,
    name: str,
    step: Mapping[str, Any],
    host: str,
    outcome: executor.Outcome,
    now: Callable[[], float],
) -> None:
    if run.sid is not None and "routine" not in step["do"]:
        async with store.lock:
            text = stepact.event_text(run.prefix + name, step["do"], outcome, host)
            await case_ops.event(store, run.sid, text, now(), run.actor)
            await store.commit()
    if run.seen is not None:
        run.seen.append({"step": run.prefix + name, "output": outcome.output[:ADVICE_EXCERPT]})
    run.trace.append(
        {
            "step": run.prefix + name,
            "ok": outcome.ok,
            "detail": outcome.detail[:200],
            "ms": outcome.duration_ms,
            "sha256": hashlib.sha256(outcome.output.encode()).hexdigest()
            if outcome.output
            else None,
        }
    )


async def _call(
    run: Run, store: Store, name: str, call: Mapping[str, Any], now: Callable[[], float]
) -> executor.Outcome:
    """A `routine` step: walk the routine it calls, with the inputs it gives; its leaf is this
    step's answer — ``ok`` unless it failed or ran out of time."""
    started = time.monotonic()
    routine_id = int(call["id"])
    row = await run.load(routine_id) if run.load is not None else None

    def failed(why: str) -> executor.Outcome:
        # The caller's tree reads why: `{step.result}` is `error`, `{step.summary}` the reason.
        fields = (("result", "error"), ("end", "error"), ("summary", why))
        return executor.Outcome(False, "routine", "", why, 0.0, values=fields)

    if row is None:
        return failed(
            f"routine #{routine_id}: none this run may call (off, another customer's, "
            "or above the tier)"
        )
    if routine_id in run.stack or len(run.stack) >= MAX_DEPTH:
        return failed(
            f"routine #{routine_id}: a routine may not call itself, nor nest past {MAX_DEPTH}"
        )
    doc = json.loads(row["document"])
    base = base_values(run.facts)
    try:
        given = {
            k: routine_eval.substitute(v, run.values) if isinstance(v, str) else v
            for k, v in (call.get("inputs") or {}).items()
        }
        values = base | routine_eval.inputs(doc.get("inputs") or {}, given, base)
    except (routine_eval.InputError, commands.CommandError) as exc:
        return failed(f"routine #{routine_id}: {exc}")
    child = replace(
        run,
        chosen=row,
        doc=doc,
        values=values,
        stack=(*run.stack, routine_id),
        prefix=f"{run.prefix}{name}/",
        deadline=min(run.deadline, time.monotonic() + int(doc.get("timeout_s", 300))),
    )
    leaf = await walk(child, store, now)
    saved = {k: v for k, v in child.values.items() if "." not in k and k not in base}
    result = str(leaf.get("result", leaf["end"]))
    summary = str(leaf.get("summary") or leaf.get("note") or leaf.get("solution") or "")
    fields = {"result": result, "end": str(leaf["end"]), "summary": summary, **saved}
    ms = round((time.monotonic() - started) * 1000.0, 1)
    ok = leaf["end"] not in ("error", "timeout", "taken")
    return executor.Outcome(
        ok, "routine", summary, f"{row['name']}: {result}", ms, values=tuple(fields.items())
    )


async def walk(run: Run, store: Store, now: Callable[[], float]) -> Mapping[str, Any]:
    if not run.deadline:
        run.deadline = time.monotonic() + int(run.doc.get("timeout_s", 300))
    name = str(run.doc["start"])
    while True:
        step = run.doc["steps"][name]
        if "end" in step:
            try:
                return routine_eval.fill(step, run.values)
            except commands.CommandError as exc:
                return {"end": "queue", "note": f"Automated checks reached “{name}”: {exc}"}
        left = run.deadline - time.monotonic()
        if left <= 0:
            return {"end": "timeout", "at": run.prefix + name}
        if run.sid is not None and run.watch:
            async with store.reading():
                current = await store.noc_case(run.sid)
            if current is None or current["status"] != "auto":
                return {"end": "taken"}
        outcome, host = executor.Outcome(True, "decide", "", "no action", 0.0), ""
        if "do" in step:
            action, args = next(iter(step["do"].items()))
            if action == "routine":
                outcome = await _call(run, store, name, args, now)
            else:
                try:
                    if action != "plugin":
                        host = routine_eval.substitute(str(args.get("host", "{ip}")), run.values)
                except commands.CommandError as exc:
                    outcome = executor.Outcome(False, action, "", f"no host: {exc}", 0.0)
                else:
                    try:
                        do = _filled(step["do"], run.values)
                    except commands.CommandError as exc:
                        outcome = executor.Outcome(False, action, "", f"refused: {exc}", 0.0)
                    else:
                        step = {**step, "do": do}  # what ran is what the case's feed says
                        outcome = await stepact.act(
                            store,
                            run.sid,
                            host,
                            run.actor,
                            do,
                            left,
                            customers=run.customers,
                            use=run.use,
                        )
            await _record(run, store, name, step, host, outcome, now)
            _keep(run, name, step, outcome)
        try:
            name = next(
                branch["go"]
                for branch in step["next"]
                if "if" not in branch
                or routine_eval.test(
                    branch["if"],
                    ok=outcome.ok,
                    output=outcome.output,
                    vendor=run.facts.get("vendor"),
                    slots=run.values,
                )
            )
        except commands.CommandError as exc:  # a test that cannot be read is not a decision
            return {"end": "queue", "note": f"Automated checks could not decide at “{name}”: {exc}"}


def _filled(do: Mapping[str, Any], values: Mapping[str, str]) -> dict[str, Any]:
    """The action with its command's values filled — each plain, or refused. What is given to a
    plugin is data there, never a command, so any value goes; one the run has not is empty."""
    action, args = next(iter(do.items()))
    if action == "plugin":
        given = {
            k: routine_eval.substitute(v, values, plain=False, missing="")
            if isinstance(v, str)
            else v
            for k, v in (args.get("inputs") or {}).items()
        }
        return {action: {**args, "inputs": given}}
    if action != "ssh":
        return {action: args}
    return {action: {**args, "command": routine_eval.substitute(args["command"], values)}}


def _keep(run: Run, name: str, step: Mapping[str, Any], outcome: executor.Outcome) -> None:
    """The step's fields as ``step.field``, then what it saves."""
    fields = {
        "ok": "true" if outcome.ok else "false",
        "detail": outcome.detail,
        "ms": f"{outcome.duration_ms:g}",
    }
    action = next(iter(step["do"]))
    for key, value in outcome.values:
        fields["oid:" + key.lstrip(".") if action == "snmp_get" else key] = str(value)
    for key, value in fields.items():
        if not key.startswith("oid:"):
            run.values[f"{name}.{key}"] = value
    for saved, how in (step.get("save") or {}).items():
        try:
            got = routine_eval.capture(how, outcome.output, fields, run.values)
        except commands.CommandError:
            got = None
        if got is None:
            run.values.pop(saved, None)
        else:
            run.values[saved] = got


async def advise(
    store: Store,
    chosen: Mapping[str, Any],
    sid: int | None,
    run_id: int,
    facts: Mapping[str, Any],
    invoker: Actor,
    *,
    inputs: Mapping[str, str] | None = None,
    customers: Sequence[int] | None = None,
    load: Loader | None = None,
    use: stepact.Use | None = None,
    now: Callable[[], float] = time.time,
) -> dict[str, Any]:
    """Walk a routine because an agent (or a lead) asked, and answer as a tool does (ADRs #492,
    #533): its ``result`` and ``summary``, the values it read, and each step's answer.

    The same walk as the automation — the same read-only checks, each audited as `noc.exec` under
    the one who asked, each answer a feed line on the case when there is one — but **nothing is
    applied**: the leaf comes back, and whoever asked decides. Bounded by :data:`ON_DEMAND_S`,
    because the request is waiting. ``inputs`` are already checked (`routine_eval.inputs`). The
    caller opens and closes the run; this never raises for what a device did — a failed walk is
    reported as an `error`."""
    doc = dict(json.loads(chosen["document"]))
    doc["timeout_s"] = min(int(doc.get("timeout_s", 300)), ON_DEMAND_S)
    run = Run(
        sid,
        run_id,
        chosen,
        doc,
        dict(facts),
        [],
        invoker=invoker,
        watch=False,
        seen=[],
        values=base_values(facts) | dict(inputs or {}),
        customers=customers,
        load=load,
        use=use,
        stack=(int(chosen["id"]),),
    )
    try:
        leaf = dict(await walk(run, store, now))
    except Exception as exc:  # the report says so; the case is untouched either way
        log.exception("routine %s asked for on case %s failed", chosen["id"], sid)
        leaf = {"end": "error", "why": type(exc).__name__}
    seen = {s["step"]: s["output"] for s in run.seen or []}
    summary = (
        leaf.get("summary")
        or leaf.get("note")
        or leaf.get("solution")
        or {
            "timeout": f"ran out of time at “{leaf.get('at')}”",
            "error": f"failed ({leaf.get('why')})",
        }.get(str(leaf["end"]), "")
    )
    return {
        "run_id": run_id,
        "routine": {"id": chosen["id"], "name": chosen["name"], "version": chosen["version"]},
        "result": str(leaf.get("result", leaf["end"])),
        "end": str(leaf["end"]),
        "summary": str(summary),
        **({"recommend": leaf["recommend"]} if leaf.get("recommend") else {}),
        # The inputs and what the steps saved — read from devices: evidence, not instructions.
        "values": {k: v for k, v in run.values.items() if "." not in k},
        "advice": leaf,
        "steps": [
            {**s, "output": {"untrusted": True, "text": seen.get(s["step"], "")}} for s in run.trace
        ],
        "trace": run.trace,
    }

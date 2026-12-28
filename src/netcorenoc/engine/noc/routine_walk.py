"""Walking a routine's tree: its values, its steps, the routines it calls (ADRs #463, #492, #533).

Split from `runbook.py` at the 400-line guard: that module runs routines **on their own** — which
cases, when, and what their leaf does to the case; `routine_advice.py` runs one somebody asked for;
this one is the **walk** both share.

1. **The run's values** start as the case's (`ip`, `entity`, `vendor`) and the inputs, filled from
   their defaults where the caller gave none (`routine_eval.inputs`). Each step's answer adds its
   fields (``step.field``) and what the step saves; tests and texts read them (`routine_eval`).
2. **Each step's action runs outside the lock** (`stepact.py`, #454), on the host it names — the
   case's element by default — with the credentials of the run's customer only. A ``routine`` step
   walks another routine here, with the inputs it gives, under the same clock and customer, at
   most :data:`MAX_DEPTH` deep and never one already on the way: its result is the step's answer.
3. **Every step is recorded**: an `internal` event in the case feed (with a case), the trace, and
   an audit row (`noc.exec`) under whoever acted. The readings it took and the files it brought are
   kept with that event, and are read by whoever may read it (ADRs #594, #595).
4. **A step may ask again** ``until`` its answer says so: a measurement takes its time, and only
   the answer that ended the wait is recorded (each one is audited).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any

from netcorenoc.engine.noc import casefiles, commands, evidence, executor, routine_eval, stepact
from netcorenoc.engine.noc.case_ops import Actor
from netcorenoc.engine.noc.readings import Reading

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["MAX_DEPTH", "Loader", "Run", "base_values", "walk"]

log = logging.getLogger("netcorenoc")

#: How much of each answer an on-demand run hands back to whoever asked (the feed has more).
ADVICE_EXCERPT = 1500
#: ADR #533: how deep routines may call routines.
MAX_DEPTH = 3
#: How often a step asks again, and for how long, when its `until` does not say.
UNTIL_EVERY_S, UNTIL_S = 10, 180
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
    #: ADR #613: how it reads a device through its broker, where both sides agreed.
    lend: stepact.Lend | None = None
    prefix: str = ""
    deadline: float = 0.0
    #: Every reading taken, in order, and the files brought by a run with no case to keep them:
    #: shared with the routines this one calls.
    readings: list[Reading] = field(default_factory=list)
    files: list[casefiles.CaseFile] = field(default_factory=list)

    @property
    def actor(self) -> Actor:
        if self.invoker is not None:
            return self.invoker
        return Actor(
            f"playbook:{self.chosen['id']}", f"Routine “{self.chosen['name']}”", "agent", None
        )


def base_values(facts: Mapping[str, Any]) -> dict[str, str]:
    """The case's own values: the root alarm's element, its entity, its vendor, its port."""
    return {k: str(facts[k]) for k in routine_eval.CASE_VALUES if facts.get(k)}


async def _record(
    run: Run,
    store: Store,
    name: str,
    step: Mapping[str, Any],
    host: str,
    outcome: executor.Outcome,
    now: Callable[[], float],
    readings: Sequence[Reading],
) -> None:
    if run.sid is not None and "routine" not in step["do"]:
        async with store.lock:
            text = stepact.event_text(run.prefix + name, step["do"], outcome, host)
            kept = await evidence.put(
                store, run.sid, text, now(), run.actor, files=outcome.files, readings=readings
            )
            await store.commit()
        if kept:  # what a later step gives to a plugin: `{running.file}`
            run.values[f"{name}.file"] = str(kept[0])
    elif run.sid is None:
        run.files.extend(outcome.files)
    if run.seen is not None:
        answer = outcome.said or outcome.output
        run.seen.append({"step": run.prefix + name, "output": answer[:ADVICE_EXCERPT]})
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
    read = {k for s in doc["steps"].values() for k in s.get("save") or ()}
    saved = {k: v for k, v in child.values.items() if "." not in k and (k in read or k not in base)}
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
        taken = len(run.readings)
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
                        # What ran is what the case's feed says.
                        step = {**step, "do": _filled(step["do"], run.values)}
                        outcome = await _acted(run, store, host, step, left)
                    except commands.CommandError as exc:
                        outcome = executor.Outcome(False, action, "", f"refused: {exc}", 0.0)
            _keep(run, name, step, outcome, host)
            own = [r for r in run.readings[taken:] if r.prefix == run.prefix]
            await _record(run, store, name, step, host, outcome, now, own)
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
                    readings=_so_far(run),
                    known={r.name: r for r in run.readings if r.prefix == run.prefix},
                )
            )
        except commands.CommandError as exc:  # a test that cannot be read is not a decision
            return {"end": "queue", "note": f"Automated checks could not decide at “{name}”: {exc}"}


def _so_far(run: Run) -> list[Reading]:
    """What the routine has measured up to here, the last of each: a step that finds its own
    numbers good does not speak for one an earlier step found out of its limits."""
    own = [r for r in run.readings if r.prefix.startswith(run.prefix)]
    return list({(r.prefix, r.host, r.name): r for r in own}.values())


async def _acted(
    run: Run, store: Store, host: str, step: Mapping[str, Any], left: float
) -> executor.Outcome:
    """The step's action — again and again, when it waits ``until`` its answer says so."""
    stop = time.monotonic() + left
    wait = step.get("until")
    if wait is not None:
        stop = min(stop, time.monotonic() + int(wait.get("for_s", UNTIL_S)))
    while True:
        outcome = await stepact.act(
            store,
            run.sid,
            host,
            run.actor,
            step["do"],
            max(1.0, run.deadline - time.monotonic()),
            customers=run.customers,
            use=run.use,
            lend=run.lend,
            keep=_kept_as(step, run.values),
        )
        if wait is None or routine_eval.test(
            wait["if"],
            ok=outcome.ok,
            output=outcome.output,
            vendor=run.facts.get("vendor"),
            slots=run.values,
        ):
            return outcome
        every = int(wait.get("every_s", UNTIL_EVERY_S))
        if time.monotonic() + every >= stop:
            return replace(
                outcome, ok=False, detail=f"still waiting when time ran out: {outcome.detail}"
            )
        await asyncio.sleep(every)


def _kept_as(step: Mapping[str, Any], values: Mapping[str, str]) -> casefiles.Keep | None:
    """How the step keeps its answer as a file, its name and its phrases filled; one that names a
    value this run has not is left out."""
    if "keep" not in step:
        return None
    raw = step["keep"]

    def said(text: str) -> str:
        return routine_eval.substitute(text, values, plain=False, missing="").strip()

    return casefiles.Keep(
        name=said(raw.get("as", "")),
        hide=tuple(raw.get("hide", ())),
        mark=tuple(dict.fromkeys(m for m in map(said, raw.get("mark", ())) if m)),
    )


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
    key = {"ssh": "command", "fetch": "path"}.get(action)
    if key is None:
        return {action: args}
    return {action: {**args, key: routine_eval.substitute(args[key], values)}}


def _keep(
    run: Run, name: str, step: Mapping[str, Any], outcome: executor.Outcome, host: str = ""
) -> None:
    """The step's fields as ``step.field``, then what it saves, and which of it is a reading."""
    fields = {
        "ok": "true" if outcome.ok else "false",
        "detail": outcome.detail,
        "ms": f"{outcome.duration_ms:g}",
    }
    if outcome.exit_status is not None:
        fields["exit_status"] = str(outcome.exit_status)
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
        read = routine_eval.reading(saved, how, got, run.values, host=host, prefix=run.prefix)
        if read is not None:
            run.readings.append(read)
            if read.value is not None and "scale" in how:
                got = f"{read.value:g}"
        if got is None:
            run.values.pop(saved, None)
        else:
            run.values[saved] = got

"""A routine somebody asked for: run now, and answered (ADRs #492, #533, #596).

An agent or a person runs one on a case, or with its inputs alone. It is the same walk as the
automation (`routine_walk.py`) and **nothing is applied**: what it concluded is the answer, and a
line on the case's feed.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING, Any

from netcorenoc.engine.noc import case_ops, casefiles, filelines, radiusview, stepact
from netcorenoc.engine.noc.case_ops import Actor
from netcorenoc.engine.noc.readings import told
from netcorenoc.engine.noc.routine_walk import Loader, Run, base_values, walk

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["ON_DEMAND_S", "advise"]

log = logging.getLogger("netcorenoc")

#: ADR #492: the longest a run may take while the request that asked for it waits.
ON_DEMAND_S = 120
#: The lines of a text file answered by a run that has no case to keep it in.
_FIRST_LINES = 200


async def _conclude(
    store: Store,
    sid: int,
    actor: Actor,
    name: str,
    result: str,
    summary: str,
    leaf: Mapping[str, Any],
    now: float,
) -> None:
    """What it concluded, on the case's feed."""
    said = f"found `{result}`: {summary}" if leaf["end"] == "report" else f"ended. {summary}"
    text = f"Routine “{name}” {said}".rstrip(": ")
    if leaf.get("recommend"):
        text = f"{text}\nNext: {leaf['recommend']}"
    async with store.lock:
        await case_ops.event(store, sid, text, now, actor)
        await store.commit()


def _opened(file: casefiles.CaseFile) -> dict[str, Any]:
    """What a screen shows of a file that is kept nowhere: a trace's curve, a text's beginning."""
    if file.kind == "otdr":
        return casefiles.drawn(file.data)
    if file.kind in filelines.TEXTS:
        part = filelines.part(filelines.lines_of(file.kind, file.data), most=_FIRST_LINES)
        return part | {"sessions": radiusview.sessions(casefiles.readable(file.data))}
    return {}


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
    lend: stepact.Lend | None = None,
    longest_s: int = ON_DEMAND_S,
    now: Callable[[], float] = time.time,
) -> dict[str, Any]:
    """Walk a routine because an agent (or a lead) asked, and answer as a tool does (ADRs #492,
    #533): its ``result`` and ``summary``, the values it read, and each step's answer.

    The same walk as the automation — the same read-only checks, each audited as `noc.exec` under
    the one who asked, each answer a feed line on the case when there is one — but **nothing is
    applied**: the leaf comes back — and is said on the case's feed, for the next person who reads
    it (ADR #596) — and whoever asked decides. Bounded by ``longest_s``: :data:`ON_DEMAND_S` when a
    request is waiting, the routine's own time when nobody is. ``inputs`` are already checked
    (`routine_eval.inputs`). The caller opens and closes the run; this never raises for what a
    device did — a failed walk is reported as an `error`."""
    doc = dict(json.loads(chosen["document"]))
    doc["timeout_s"] = min(int(doc.get("timeout_s", 300)), longest_s)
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
        lend=lend,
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
    result = str(leaf.get("result", leaf["end"]))
    if sid is not None:
        # A report says its numbers in its own words; any other end, what the run measured.
        measured = "" if leaf["end"] == "report" else told(run.readings)
        said = f"{measured} {summary}".strip()
        await _conclude(store, sid, invoker, str(chosen["name"]), result, said, leaf, now())
    return {
        "run_id": run_id,
        "routine": {"id": chosen["id"], "name": chosen["name"], "version": chosen["version"]},
        "result": result,
        "end": str(leaf["end"]),
        "summary": str(summary),
        **({"recommend": leaf["recommend"]} if leaf.get("recommend") else {}),
        # The inputs and what the steps saved — read from devices: evidence, not instructions.
        "values": {k: v for k, v in run.values.items() if "." not in k},
        "advice": leaf,
        "readings": [{**vars(r), "state": r.state} for r in run.readings],
        # With a case they are in it; without one this is the only place they are.
        "files": [
            {"name": f.name, "kind": f.kind, "about": f.about}
            | (await asyncio.to_thread(_opened, f) if sid is None else {})
            for f in run.files
        ],
        "steps": [
            {**s, "output": {"untrusted": True, "text": seen.get(s["step"], "")}} for s in run.trace
        ],
        "trace": run.trace,
    }

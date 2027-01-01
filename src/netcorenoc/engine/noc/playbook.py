"""Routines (formerly playbooks): troubleshooting trees written once, run in one call (ADRs #463,
#533).

A routine is what an engineer does on a case, written down as a tree: check this, then —
depending on the answer — check that, until a leaf says how it ends. It runs **on its own** on a
case it matches, before anyone is called, and **on demand**, as a tool: an agent calls it with its
inputs and reads back one result instead of a session of commands (ADR #492). The owner's example:

    xcvr     — SSH `xcvrs show xcvr {xcvr}` on {host}; save AdminState and LinkStatus
      Admin UP, Link DOWN → report `link_down`: "Circuit {circuit} down — call Zayo by email"
      otherwise           → report `link_up`

**A routine is data, never code** — the same rule as the model file (#405). It is a JSON document
validated field by field when it is stored: known keys only, bounded sizes, every branch reaching
a leaf, no cycle, and **every command read-only** (`commands.check`). Nothing in it is evaluated:
its tests are fixed keys (`routine_eval.py`), and a value goes into a command only when it is
plain. A device's own text decides branches; it can never become a command.

Shape (`validate` is the authority; `docs/console.md` shows it whole)::

    {"name": "...", "description": "what it checks, when to call it",
     "inputs": {"host": {"type": "host", "description": "...", "default": "{ip}"},
                "xcvr": {"type": "text", "description": "...", "required": true}},
     # optional: the cases it is for, and the alarm it works on. It runs on them on its own…
     "match": {"vendors": [...], "interfaces": [...], "trap_oids": [...], "severities": [...]},
     "on_demand": true,   # …unless it says it waits to be asked
     "timeout_s": 300, "start": "xcvr",
     "steps": {
        "xcvr": {"do": {"ssh": {"host": "{host}", "command": "xcvrs show xcvr {xcvr}"}},
                 "save": {"admin": {"after": "AdminState"}, "link": {"after": "LinkStatus"}},
                 "next": [{"if": {"value": "link", "is": "DOWN"}, "go": "down"}, {"go": "up"}]},
        "down": {"end": "report", "result": "link_down", "summary": "Circuit {xcvr} down …"},
        "up":   {"end": "report", "result": "link_up", "summary": "…"}}}

**Actions** (`do`, one each): ``reach``, ``ping`` and ``trace`` (from the appliance, no credential —
`probes.py`), ``ssh`` and ``snmp_get`` (with the vault's credential for the host), and
``routine`` — another routine, called with inputs, whose result this step branches on: a tree
built from trees already written. Each device action takes a ``host`` (default ``{ip}``, the case's
element), so one routine reads two devices and compares them. **Ends**: ``resolve``, ``pending``,
``queue`` (what the automation applies; ADR #463) and ``report`` — a result and a summary for
whoever called it. Pure.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from netcorenoc.engine.noc import routine_steps
from netcorenoc.engine.noc.routine_eval import BUILT_IN
from netcorenoc.engine.noc.routine_names import (
    NAME,
    Names,
    PlaybookError,
    keys,
    strings,
    text,
)
from netcorenoc.engine.noc.routine_saves import limited
from netcorenoc.engine.noc.routine_steps import (
    ACTIONS,
    ENDS,
    INPUT_TYPES,
    inputs_of,
)

__all__ = [
    "ACTIONS",
    "ENDS",
    "INPUT_TYPES",
    "MAX_DOCUMENT",
    "MAX_STEPS",
    "PlaybookError",
    "callees",
    "canonical",
    "contract",
    "located",
    "matches",
    "runs_alone",
    "validate",
]

MAX_DOCUMENT = 64 * 1024
MAX_STEPS = 32
TIMEOUT_RANGE = (30, 1800)


def validate(document: Any) -> dict[str, Any]:
    """The routine, checked whole; a :class:`PlaybookError` naming the first thing wrong."""
    doc = keys(
        "playbook",
        document,
        {"name", "description", "inputs", "match", "on_demand", "timeout_s", "start", "steps"},
        {"name", "start", "steps"},
    )
    if not (isinstance(doc["name"], str) and 0 < len(doc["name"].strip()) <= 80):
        raise PlaybookError("name: 1 to 80 characters")
    text("description", doc.get("description", ""), 2000)
    inputs = inputs_of(doc.get("inputs", {}))
    if not isinstance(doc.get("on_demand", False), bool):
        raise PlaybookError("on_demand: true or false")
    if "match" in doc:
        _match(doc["match"])
    if runs_alone(doc):
        alone = [n for n, f in inputs.items() if f.get("required", "default" not in f)]
        if alone:
            raise PlaybookError(
                f"inputs.{alone[0]}: a routine that runs on its own (`match`) needs a default"
            )
    timeout = doc.get("timeout_s", 300)
    if not isinstance(timeout, int) or not TIMEOUT_RANGE[0] <= timeout <= TIMEOUT_RANGE[1]:
        raise PlaybookError(f"timeout_s: {TIMEOUT_RANGE[0]} to {TIMEOUT_RANGE[1]} seconds")
    steps = doc["steps"]
    if not isinstance(steps, dict) or not 1 <= len(steps) <= MAX_STEPS:
        raise PlaybookError(f"steps: one to {MAX_STEPS}")
    bad = sorted(n for n in steps if not NAME.match(n))
    if bad:
        raise PlaybookError(f"steps: {bad[0]!r} — lower-case letters, digits and _")
    if doc["start"] not in steps:
        raise PlaybookError(f"start: no step {doc['start']!r}")
    acts = {
        name: next(iter(s["do"]), None)
        if isinstance(s, dict) and isinstance(s.get("do"), dict)
        else None
        for name, s in steps.items()
    }
    saved = {
        str(v)
        for s in steps.values()
        if isinstance(s, dict) and isinstance(s.get("save"), dict)
        for v in s["save"]
    }
    clash = sorted(saved & (set(inputs) | set(BUILT_IN)))
    if clash or not all(NAME.match(v) for v in saved):
        raise PlaybookError(f"save: {(clash or sorted(saved))[0]!r} — a new lower-case name")
    judged = {n for s in steps.values() if isinstance(s, dict) for n in limited(s.get("save"))}
    keeping = {n for n, s in steps.items() if isinstance(s, dict) and "keep" in s}
    names = Names(set(inputs), saved, acts, frozenset(judged), frozenset(keeping))
    graph = {name: routine_steps.step(name, raw, names, set(steps)) for name, raw in steps.items()}
    _acyclic(graph, doc["start"])
    if len(canonical(doc).encode()) > MAX_DOCUMENT:
        raise PlaybookError("playbook: at most 64 KiB")
    return doc


def _match(spec: Any) -> None:
    match = keys("match", spec, {"vendors", "interfaces", "trap_oids", "severities"})
    if not match:
        raise PlaybookError("match: at least one of vendors, interfaces, trap_oids, severities")
    strings("match.vendors", match.get("vendors", []), most=20, longest=64)
    strings("match.interfaces", match.get("interfaces", []), most=20, longest=64)
    oids = strings("match.trap_oids", match.get("trap_oids", []), most=50, longest=200)
    if not all(re.fullmatch(r"\.?\d+(\.\d+)*", o) for o in oids):
        raise PlaybookError("match.trap_oids: numeric OIDs (a prefix matches its subtree)")
    severities = strings("match.severities", match.get("severities", []), most=5, longest=16)
    if set(severities) - {"critical", "major", "minor", "warning", "indeterminate"}:
        raise PlaybookError("match.severities: critical, major, minor, warning, indeterminate")


def _acyclic(graph: Mapping[str, Sequence[str]], start: str) -> None:
    state: dict[str, int] = {}

    def visit(node: str) -> None:
        if state.get(node) == 1:
            raise PlaybookError(f"steps.{node}: a cycle — every path must reach an end")
        if state.get(node) == 2:
            return
        state[node] = 1
        for target in graph[node]:
            visit(target)
        state[node] = 2

    visit(start)
    unreachable = sorted(set(graph) - set(state))
    if unreachable:
        raise PlaybookError(f"steps.{unreachable[0]}: not reachable from start")


def canonical(document: Mapping[str, Any]) -> str:
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def runs_alone(document: Mapping[str, Any]) -> bool:
    """Does it run on its own on a case it matches? Only with a `match` (ADR #533: one without is
    a tool, run on demand), and not when it says it waits to be asked (ADR #616)."""
    return bool(document.get("match")) and not document.get("on_demand")


def matches(document: Mapping[str, Any], facts: Mapping[str, Any]) -> bool:
    """Does a situation, described by ``facts`` (vendors, trap_oids, severity, places), match? One
    with no `match` matches every case of its customer when asked for, and none on its own."""
    match = document.get("match") or {}
    vendors = {v.lower() for v in match.get("vendors", [])}
    if vendors and not vendors & {str(v).lower() for v in facts.get("vendors", ())}:
        return False
    prefixes = [o.lstrip(".") for o in match.get("trap_oids", [])]
    oids = [str(o).lstrip(".") for o in facts.get("trap_oids", ())]
    if prefixes and not any(o == p or o.startswith(p + ".") for o in oids for p in prefixes):
        return False
    severities = set(match.get("severities", []))
    if severities and facts.get("severity") not in severities:
        return False
    return not match.get("interfaces") or _place(match, facts) is not None


def _place(match: Mapping[str, Any], facts: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """The first of the situation's alarms, the root's first, that is where the match says."""
    vendors = {v.lower() for v in match.get("vendors", [])}
    kinds = tuple(i.lower() for i in match.get("interfaces", []))
    for place in facts.get("places", ()):
        if vendors and str(place.get("vendor")).lower() not in vendors:
            continue
        if not kinds or str(place.get("interface") or "").lower().startswith(kinds):
            return dict(place)
    return None


def located(document: Mapping[str, Any], facts: Mapping[str, Any]) -> dict[str, Any]:
    """``facts`` with the element and the port this routine works on (ADR #600): the first alarm
    of the vendor and on the kind of interface it is for, the probable root's when it says
    neither. One for `Optics` reads the transponder, though the root is the line that lost light."""
    match = document.get("match") or {}
    asks = match.get("vendors") or match.get("interfaces")
    return {**facts, **((_place(match, facts) if asks else None) or {})}


def callees(document: Mapping[str, Any]) -> list[int]:
    """The routines this one calls (its `routine` steps), each once, in step order."""
    found: list[int] = []
    for step in document["steps"].values():
        call = (step.get("do") or {}).get("routine")
        if call and int(call["id"]) not in found:
            found.append(int(call["id"]))
    return found


def contract(document: Mapping[str, Any]) -> dict[str, Any]:
    """What a caller needs to call it, as an MCP tool says it: its inputs, and what it may answer —
    each result its ends report, once, with every summary it may come with (ADR #533)."""
    inputs = {
        name: {
            "type": spec["type"],
            "description": spec.get("description", ""),
            "required": bool(spec.get("required", "default" not in spec)),
            **({"default": spec["default"]} if "default" in spec else {}),
        }
        for name, spec in (document.get("inputs") or {}).items()
    }
    results: dict[tuple[str, str], list[str]] = {}
    for step in document["steps"].values():
        if "end" not in step:
            continue
        said = results.setdefault((str(step.get("result", step["end"])), str(step["end"])), [])
        text = step.get("summary") or step.get("solution") or step.get("note") or ""
        if text and text not in said:
            said.append(text)
    return {
        "inputs": inputs,
        "results": [
            {"result": result, "end": end, "summaries": said}
            for (result, end), said in results.items()
        ],
        "runs_alone": runs_alone(document),
    }

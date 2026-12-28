"""What a step keeps of its answer: a value, or a reading with its unit and its limits (ADRs #533,
#594).

``{"osnr": {"number_after": "OSNR", "unit": "dB", "min": 24}}`` — the first key says how the value
is read; the others make it a **reading**: the case shows it with its unit, against its limits, and
a branch asks ``{"within": false}`` instead of repeating the numbers. A limit is a number or a
value's name, so one routine serves channels whose limits differ: ``"min": "osnr_min"``, an input.

``"keep": {"as": "{entity}.conf", "hide": ["license udi"], "mark": ["{port}"]}`` keeps the whole
answer as a file of the case (ADR #602): its name, what else to hide in it beside the secrets every
file loses, and the phrases to look for, whose lines the case shows first.

Pure.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from netcorenoc.engine.noc.routine_eval import ABOUT, COMMON_FIELDS, FIELDS, REF
from netcorenoc.engine.noc.routine_names import (
    OPEN,
    Names,
    PlaybookError,
    keys,
    number,
    strings,
    text,
)

__all__ = ["CAPTURES", "KEEPS", "keeps", "limited", "saves"]

MAX_SAVES = 10
#: The actions whose answer can be a file of the case.
KEEPS = ("ssh", "fetch", "plugin")
MAX_PHRASES = 12
CAPTURES = ("after", "number_after", "line_with", "count", "field", "oid")


def limited(save: Any) -> set[str]:
    """The values of a step's `save` that have a limit, before any of it is checked."""
    if not isinstance(save, Mapping):
        return set()
    return {
        str(n) for n, how in save.items() if isinstance(how, Mapping) and {"min", "max"} & set(how)
    }


def saves(where: str, save: Any, action: str, names: Names) -> None:
    save = keys(where, save, set(save) if isinstance(save, dict) else set())
    if not 1 <= len(save) <= MAX_SAVES:
        raise PlaybookError(f"{where}: one to {MAX_SAVES} values")
    for name, how in save.items():
        at = f"{where}.{name}"
        how = keys(at, how, {*CAPTURES, *ABOUT})
        asked = [kind for kind in CAPTURES if kind in how]
        if len(asked) != 1:
            raise PlaybookError(f"{at}: exactly one of {', '.join(CAPTURES)}")
        kind, raw = asked[0], how[asked[0]]
        text(f"{at}.{kind}", raw, 200)
        if not raw:
            raise PlaybookError(f"{at}.{kind}: not empty")
        if kind == "field" and action not in OPEN and raw not in FIELDS[action] | COMMON_FIELDS:
            raise PlaybookError(f"{at}.field: a {action} step has no field {raw!r}")
        elif kind == "oid" and action != "snmp_get":
            raise PlaybookError(f"{at}.oid: only an snmp_get step reads OIDs")
        elif kind not in ("field", "oid"):
            names.check(f"{at}.{kind}", raw)
        _reading(at, kind, how, names)


def keeps(where: str, raw: Any, action: str | None, names: Names) -> None:
    """How a step keeps its answer as a file of the case (ADR #602)."""
    if action not in KEEPS:
        raise PlaybookError(f"{where}: only {', '.join(KEEPS)} bring something to keep")
    raw = keys(where, raw, {"as", "hide", "mark"})
    names.check(f"{where}.as", text(f"{where}.as", raw.get("as", ""), 120))
    strings(f"{where}.hide", raw.get("hide", []), most=MAX_PHRASES, longest=80)
    for phrase in strings(f"{where}.mark", raw.get("mark", []), most=MAX_PHRASES, longest=80):
        names.check(f"{where}.mark", phrase)
    if not all(p.strip() for key in ("hide", "mark") for p in raw.get(key, [])):
        raise PlaybookError(f"{where}: each phrase has something in it")


def _reading(at: str, kind: str, how: Mapping[str, Any], names: Names) -> None:
    """What makes a value a reading: its label, its unit, its scale and its limits."""
    if not ABOUT & set(how):
        return
    if kind == "line_with":
        raise PlaybookError(f"{at}: a line of text has no unit and no limits")
    text(f"{at}.label", how.get("label", ""), 40)
    text(f"{at}.unit", how.get("unit", ""), 12)
    if "scale" in how:
        number(f"{at}.scale", how["scale"])
        if not how["scale"]:
            raise PlaybookError(f"{at}.scale: not zero")
    for key in ("min", "max"):
        limit = how.get(key)
        if isinstance(limit, str) and REF.fullmatch(limit):
            names.known(f"{at}.{key}", limit)
        elif key in how:
            number(f"{at}.{key}", limit)

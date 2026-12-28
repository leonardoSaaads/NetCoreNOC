"""What a routine reads and decides by, at run time: its values, its tests, its texts (ADR #533).

A routine run keeps one table of **values**, each a text, under a name:

* the case's: ``ip``, ``entity`` and ``vendor`` — the root alarm's element (ADR #463);
* its **inputs**, as the caller gave them or as their defaults say (``{"host": "10.0.0.9"}``);
* what a step **saved** from its answer (``"save": {"link": {"after": "LinkStatus"}}``);
* every step's own **fields**, as ``step.field``: ``ping1.loss_pct``, ``path.worst_hop``,
  ``zayo.result`` — whatever the action reports (:data:`FIELDS`).

A text names a value as ``{name}``. **Into a command or a test's phrase only a plain value goes**
(``[A-Za-z0-9./:_-]``, refused otherwise): a device's own text decides a branch, it can never
become a command (ADR #463). Into what a routine *says* — a report's summary, a leaf's note, a
customer update — any value goes, cut to :data:`VALUE_TEXT` characters and stripped of control
characters, because a reader reads it, nothing runs it.

**A test** (`if`) holds when every key in it holds; ``any`` holds when one of its tests does.
Nothing is evaluated: the keys are fixed — on the answer (``ok``, ``contains``, ``not_contains``,
``number_after`` with ``above``/``below``, ``vendor``) and on a value (``value`` with ``is``,
``is_not``, ``is_one_of``, ``has``, ``above``, ``below``, ``is_set``, or compared with another
value: ``above_value``, ``below_value``, ``differs_from``, each with an optional margin ``by``). A
value the run never set is a test that does not hold, unless it asks ``is_set: false``.

Pure.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from netcorenoc.engine.noc import casefiles, cases, commands, routine_text
from netcorenoc.engine.noc.readings import Reading, within

__all__ = [
    "ABOUT",
    "BUILT_IN",
    "CASE_VALUES",
    "FIELDS",
    "KEPT_FIELDS",
    "REF",
    "UNREAD",
    "VALUE_TEXT",
    "InputError",
    "capture",
    "fill",
    "inputs",
    "reading",
    "references",
    "substitute",
    "test",
]

#: A value's name: an input's, a saved value's, or a step's field (``step.field``).
REF = re.compile(r"[a-z][a-z0-9_]{0,39}(?:\.[a-z][a-z0-9_]{0,39})?")
_PLACEHOLDER = re.compile(r"\{([^{}]*)\}")
_PLAIN = re.compile(r"^[A-Za-z0-9./:_-]{1,200}$")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
#: The case's own values, set before the first step.
BUILT_IN = ("ip", "entity", "vendor")
#: And where the alarm is (ADR #598): `interface` as the trap names it (`Optics0/0/0/1`), `port`
#: its place alone (`0/0/0/1`), `index` its ifIndex. A routine may name an input or a reading the
#: same, as routines written before did: its own then stands for the case's.
CASE_VALUES = (*BUILT_IN, "port", "interface", "index")
#: The most of one value a text a routine says carries.
VALUE_TEXT = 200
#: What a note or a summary shows for a value the run never read.
UNREAD = "(not read)"
#: What each action reports beside its answer, as ``step.field`` (every one also has ``ok``,
#: ``detail`` and ``ms``). A sub-routine's step reports its result and every value it saved.
FIELDS: dict[str, frozenset[str]] = {
    "reach": frozenset(),
    "ping": frozenset(
        {"address", "sent", "received", "loss_pct", "rtt_min_ms", "rtt_avg_ms", "rtt_max_ms"}
    ),
    "trace": frozenset(
        {
            "address",
            "reached",
            "hops",
            "last_hop",
            "loss_pct",
            "rtt_avg_ms",
            "degraded",
            "worst_hop",
            "worst_hop_ttl",
            "worst_hop_loss_pct",
            "worst_why",
        }
    ),
    "ssh": frozenset({"exit_status"}),
    "snmp_get": frozenset(),
    "fetch": casefiles.FIELDS,
    "routine": frozenset({"result", "end", "summary"}),
}
COMMON_FIELDS = frozenset({"ok", "detail", "ms"})
#: What a step that keeps its answer as a file also reports (ADR #602): `{running.lines}`, and
#: `{running.file}`, the file itself, to give to a plugin.
KEPT_FIELDS = casefiles.PLAIN
#: What makes a saved value a reading (ADR #594): how it is shown, and the limits it should keep.
ABOUT = frozenset({"label", "unit", "min", "max", "scale"})


def references(text: str) -> list[str]:
    """The names ``text`` refers to as ``{name}``; a :class:`ValueError` for a brace that is not
    a placeholder."""
    names = _PLACEHOLDER.findall(text)
    rest = _PLACEHOLDER.sub("", text)
    if "{" in rest or "}" in rest:
        raise ValueError("a brace that is not a {placeholder}")
    for name in names:
        if not REF.fullmatch(name):
            raise ValueError(f"{{{name}}} is not a value's name")
    return names


_HOST = re.compile(r"^[A-Za-z0-9.:_-]{1,253}$")


class InputError(ValueError):
    """An input a routine cannot run with, with the sentence why (the caller's 400)."""


def inputs(
    spec: Mapping[str, Mapping[str, Any]],
    given: Mapping[str, Any],
    base: Mapping[str, str | None],
) -> dict[str, str]:
    """The run's inputs: what the caller gave, else each one's default filled from the case's
    values (``base``) — checked against its type: a ``host`` is an address or a plain name, a
    ``text`` plain (it may go into a command), a ``number`` a number."""
    unknown = sorted(set(given) - set(spec))
    if unknown:
        raise InputError(f"inputs.{unknown[0]}: the routine takes no such input")
    out: dict[str, str] = {}
    for name, field in spec.items():
        raw = given.get(name)
        if raw is None or raw == "":
            if "default" not in field:
                if field.get("required", True):
                    about = field.get("description") or field["type"]
                    raise InputError(f"inputs.{name}: required — {about}")
                continue
            raw = field["default"]
            if isinstance(raw, str):
                try:
                    raw = substitute(raw, base)
                except commands.CommandError:
                    raise InputError(
                        f"inputs.{name}: give it — its default {field['default']} has no value "
                        "here (no case, or the case lacks it)"
                    ) from None
        text = str(raw).strip()
        kind = field["type"]
        if kind == "number" and (isinstance(raw, bool) or routine_text.number(text) is None):
            raise InputError(f"inputs.{name}: a number")
        if kind == "host" and not _HOST.match(text):
            raise InputError(f"inputs.{name}: an address or a plain host name")
        if kind == "text" and not _PLAIN.match(text):
            raise InputError(f"inputs.{name}: plain text — letters, digits and . / : _ -")
        out[name] = text
    return out


def _clean(value: str) -> str:
    return _CONTROL.sub(" ", value)[:VALUE_TEXT]


def substitute(
    text: str,
    values: Mapping[str, str | None],
    *,
    plain: bool = True,
    missing: str | None = None,
) -> str:
    """``text`` with each ``{name}`` filled from ``values``. ``plain`` (a command, a test's phrase):
    each value must be plain, else :class:`commands.CommandError`. Otherwise (a text a routine
    says) any value goes, bounded. A name the run never set is ``missing`` when one is given, else
    a :class:`commands.CommandError`."""

    def one(found: re.Match[str]) -> str:
        name = found.group(1)
        value = values.get(name)
        if (value is None or value == "") and missing is not None:
            return missing
        if value is None or value == "":
            raise commands.CommandError(f"{{{name}}}: no value for it in this run")
        if plain and not _PLAIN.match(value):
            raise commands.CommandError(f"{{{name}}}: the value is not plain enough for a command")
        return value if plain else _clean(value)

    return _PLACEHOLDER.sub(one, text)


def fill(leaf: Mapping[str, Any], values: Mapping[str, str | None]) -> dict[str, Any]:
    """A leaf with its texts filled — the customer update, the solution, the note, a report's
    summary and recommendation. What the NOC reads (a note, a summary, a recommendation) shows a
    value the run never read as :data:`UNREAD`; what a case keeps (the customer update, the
    solution) must have every value: a :class:`commands.CommandError` otherwise, or when a text
    outgrows its field once filled."""
    out = dict(leaf)
    for key in ("note", "summary", "recommend"):
        if key in out:
            out[key] = substitute(out[key], values, plain=False, missing=UNREAD)
    if "solution" in out:
        out["solution"] = substitute(out["solution"], values, plain=False)
    if "update" in out:
        out["update"] = {k: substitute(v, values, plain=False) for k, v in out["update"].items()}
        for name, text in out["update"].items():
            if len(text) > cases.FIELD_LIMITS[name][1]:
                raise commands.CommandError(f"update.{name}: longer than its field once filled")
    if len(out.get("solution", "")) > cases.FIELD_LIMITS["solution"][1]:
        raise commands.CommandError("solution: longer than its field once filled")
    return out


def capture(
    how: Mapping[str, Any],
    output: str,
    fields: Mapping[str, str],
    values: Mapping[str, str | None],
) -> str | None:
    """One saved value from a step's answer, or None when it is not there. ``how`` is one of
    ``after`` (the word after a label), ``number_after``, ``line_with`` (the whole line holding a
    phrase), ``count`` (how many times a phrase occurs), ``field`` (one of the step's fields) or
    ``oid`` (an SNMP value), beside what makes it a reading (:data:`ABOUT`). A label or phrase may
    name values (``"line_with": "xcvr {xcvr}"``)."""
    ((kind, raw),) = ((k, v) for k, v in how.items() if k not in ABOUT)
    if kind == "field":
        return fields.get(str(raw))
    if kind == "oid":
        return fields.get("oid:" + str(raw).lstrip("."))
    phrase = substitute(str(raw), values)
    if kind == "after":
        return routine_text.after(output, phrase)
    if kind == "count":
        return str(output.lower().count(phrase.lower()))
    if kind == "line_with":
        line = next((ln for ln in output.splitlines() if phrase.lower() in ln.lower()), None)
        return None if line is None else _clean(line.strip())
    return routine_text.number_after(output, phrase)


def reading(
    name: str,
    how: Mapping[str, Any],
    got: str | None,
    values: Mapping[str, str | None],
    *,
    host: str = "",
    prefix: str = "",
) -> Reading | None:
    """The reading a saved value is, or None when nothing makes it one. A limit that names a value
    this run has not set is no limit."""
    if not ABOUT & set(how):
        return None

    def limit(key: str) -> float | None:
        raw = how.get(key)
        return routine_text.number(values.get(raw)) if isinstance(raw, str) else raw

    value = routine_text.number(got)
    if value is not None and "scale" in how:
        value = round(value * how["scale"], 9)
    label = str(how.get("label") or name.replace("_", " "))
    unit = str(how.get("unit") or "")
    return Reading(name, label, value, unit, limit("min"), limit("max"), host, prefix)


def _same(a: str, b: Any) -> bool:
    x, y = routine_text.number(a), routine_text.number(str(b))
    if x is not None and y is not None:
        return x == y
    return a.strip().lower() == str(b).strip().lower()


def _on_value(cond: Mapping[str, Any], values: Mapping[str, str | None]) -> bool:
    value = values.get(str(cond["value"]))
    if "is_set" in cond and bool(cond["is_set"]) != (value is not None):
        return False
    if value is None:
        return "is_set" in cond and not cond["is_set"]
    number = routine_text.number(value)
    if "is" in cond and not _same(value, cond["is"]):
        return False
    if "is_not" in cond and _same(value, cond["is_not"]):
        return False
    if "is_one_of" in cond and not any(_same(value, v) for v in cond["is_one_of"]):
        return False
    if "has" in cond and substitute(cond["has"], values).lower() not in value.lower():
        return False
    for key, wanted in (("above", 1), ("below", -1)):
        if key in cond and (number is None or (number - cond[key]) * wanted <= 0):
            return False
    margin = float(cond.get("by", 0))
    for key, wanted in (("above_value", 1), ("below_value", -1)):
        if key in cond:
            other = routine_text.number(values.get(str(cond[key])))
            if number is None or other is None or (number - other) * wanted <= margin:
                return False
    if "differs_from" in cond:
        raw = values.get(str(cond["differs_from"]))
        if raw is None:
            return False
        other = routine_text.number(raw)
        if number is not None and other is not None:
            if abs(number - other) <= margin:
                return False
        elif _same(value, raw):
            return False
    return True


def test(
    cond: Mapping[str, Any],
    *,
    ok: bool,
    output: str,
    vendor: str | None,
    slots: Mapping[str, str | None] | None = None,
    readings: Sequence[Reading] = (),
    known: Mapping[str, Reading] | None = None,
) -> bool:
    """One `if`: every key in it must hold (``any``: one of its tests). ``slots`` are the run's
    values; ``readings`` what ``within`` asks about, the last of each the run took, and ``known``
    those by name, for a ``value`` (ADR #594). A phrase naming a value
    the run cannot fill plainly raises :class:`commands.CommandError`: a test that cannot be read
    is not a decision."""
    values = slots or {}
    if "any" in cond and not any(
        test(c, ok=ok, output=output, vendor=vendor, slots=values, readings=readings, known=known)
        for c in cond["any"]
    ):
        return False
    if "within" in cond:
        one = (known or {}).get(str(cond.get("value")))
        about = readings if "value" not in cond else [one] if one is not None else []
        if within(about) is not cond["within"]:
            return False
    if "value" in cond:
        tested = set(cond) - {"value", "within"}
        return (not tested or _on_value(cond, values)) and test(
            {k: v for k, v in cond.items() if k in ("ok", "contains", "not_contains", "vendor")},
            ok=ok,
            output=output,
            vendor=vendor,
            slots=values,
        )
    text = output.lower()

    def phrase(key: str) -> str:
        return substitute(cond[key], values).lower()

    if "ok" in cond and cond["ok"] != ok:
        return False
    if "contains" in cond and phrase("contains") not in text:
        return False
    if "not_contains" in cond and phrase("not_contains") in text:
        return False
    if "vendor" in cond and (vendor or "").lower() != cond["vendor"].lower():
        return False
    if "number_after" in cond:
        number = routine_text.number(routine_text.number_after(output, phrase("number_after")))
        if number is None:
            return False
        if "above" in cond and not number > cond["above"]:
            return False
        if "below" in cond and not number < cond["below"]:
            return False
    return True

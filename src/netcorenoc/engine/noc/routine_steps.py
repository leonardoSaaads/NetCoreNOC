"""How each part of a routine is checked: its inputs, steps, actions, tests, saves and ends (ADR
#533).

Split from `playbook.py` at the 400-line guard, on the seam the document already had: the routine
as a whole — its name, its match, its graph — is checked there; each part of it here, each with
the path to the first thing wrong. What a text in a routine may name (`Names`) is decided once:
the case's values, the routine's inputs, what its steps save, and its steps' fields.

Pure.
"""

from __future__ import annotations

import re
from typing import Any

from netcorenoc.engine.noc import casefiles, cases, commands, probes
from netcorenoc.engine.noc.routine_eval import BUILT_IN, CASE_VALUES, REF, references
from netcorenoc.engine.noc.routine_names import (
    NAME,
    Names,
    PlaybookError,
    bounded,
    keys,
    number,
    strings,
    text,
)
from netcorenoc.engine.noc.routine_saves import keeps, saves

__all__ = [
    "ACTIONS",
    "ENDS",
    "EVERY_S",
    "FOR_S",
    "INPUT_TYPES",
    "NAME",
    "REPEATED",
    "Names",
    "PlaybookError",
    "inputs_of",
    "keys",
    "step",
    "strings",
    "text",
]

MAX_INPUTS = 10
ACTIONS = ("reach", "ping", "trace", "ssh", "snmp_get", "fetch", "plugin", "routine")
#: The actions a step may repeat `until` its answer says so: they only read, so asking again does
#: nothing twice.
REPEATED = ("reach", "ping", "ssh", "snmp_get", "fetch")
EVERY_S, FOR_S = (5, 300), (10, 1800)
ENDS = ("resolve", "pending", "queue", "report")
INPUT_TYPES = ("host", "text", "number")
_PLUGIN = re.compile(r"[a-z][a-z0-9-]{0,39}")
#: An action a plugin's document names, or a tool as its MCP server does.
_PLUGIN_ACTION = re.compile(r"[A-Za-z0-9_.-]{1,128}\Z")
_CONDITIONS = frozenset(
    {"ok", "contains", "not_contains", "number_after", "above", "below", "vendor", "any", "within"}
)
_ON_VALUE = frozenset(
    {"is", "is_not", "is_one_of", "has", "is_set", "above_value", "below_value", "differs_from"}
)


def inputs_of(spec: Any) -> dict[str, dict[str, Any]]:
    inputs = keys("inputs", spec, set(spec) if isinstance(spec, dict) else set())
    if len(inputs) > MAX_INPUTS:
        raise PlaybookError(f"inputs: at most {MAX_INPUTS}")
    for name, field in inputs.items():
        where = f"inputs.{name}"
        if not NAME.match(name) or name in BUILT_IN:
            raise PlaybookError(f"{where}: lower-case letters, digits and _, not ip/entity/vendor")
        field = keys(where, field, {"type", "description", "required", "default"}, {"type"})
        if field["type"] not in INPUT_TYPES:
            raise PlaybookError(f"{where}.type: one of {', '.join(INPUT_TYPES)}")
        if not (isinstance(field.get("description", ""), str)):
            raise PlaybookError(f"{where}.description: a text")
        text(f"{where}.description", field.get("description", ""), 300)
        if not isinstance(field.get("required", "default" not in field), bool):
            raise PlaybookError(f"{where}.required: true or false")
        if "default" in field:
            default = field["default"]
            if not isinstance(default, str | int | float) or isinstance(default, bool):
                raise PlaybookError(f"{where}.default: a text or a number")
            if isinstance(default, str):
                try:
                    named = references(text(f"{where}.default", default, 200))
                except ValueError as exc:
                    raise PlaybookError(f"{where}.default: {exc}") from None
                if set(named) - set(CASE_VALUES):
                    raise PlaybookError(
                        f"{where}.default: it may name only {', '.join(CASE_VALUES)}"
                    )
    return inputs


def _condition(where: str, cond: Any, names: Names, *, nested: bool = False) -> None:
    allowed = set(_CONDITIONS) | {"value"} | _ON_VALUE | {"by"}
    cond = keys(where, cond, allowed)
    if not cond:
        raise PlaybookError(f"{where}: an empty test; leave `if` out for the default branch")
    if "any" in cond:
        if nested:
            raise PlaybookError(f"{where}.any: one level only")
        tests = cond["any"]
        if not isinstance(tests, list) or not 1 <= len(tests) <= 8:
            raise PlaybookError(f"{where}.any: one to eight tests")
        for i, sub in enumerate(tests):
            _condition(f"{where}.any[{i}]", sub, names, nested=True)
    for key in ("ok", "within"):
        if key in cond and not isinstance(cond[key], bool):
            raise PlaybookError(f"{where}.{key}: true or false")
    if "within" in cond and not names.limited and "routine" not in names.steps.values():
        raise PlaybookError(f"{where}.within: no value here has a `min` or a `max`")
    for key in ("contains", "not_contains", "number_after", "vendor", "has"):
        if key in cond and not (isinstance(cond[key], str) and 0 < len(cond[key]) <= 200):
            raise PlaybookError(f"{where}.{key}: a text of at most 200 characters")
        if key in cond and key != "vendor":
            names.check(f"{where}.{key}", cond[key])
    for key in ("above", "below", "by"):
        if key in cond:
            number(f"{where}.{key}", cond[key])
    on_value = sorted(set(cond) & _ON_VALUE)
    if "value" in cond:
        if not (isinstance(cond["value"], str) and REF.fullmatch(cond["value"])):
            raise PlaybookError(f"{where}.value: a value's name")
        names.known(f"{where}.value", cond["value"])
        if "number_after" in cond:
            raise PlaybookError(f"{where}: number_after tests the answer, value a value: one")
        if "within" in cond and cond["value"] not in names.limited:
            raise PlaybookError(f"{where}.within: {cond['value']} has no `min` or `max`")
        if not on_value and not ({"above", "below", "within"} & set(cond)):
            raise PlaybookError(f"{where}: what to test the value for (is, above, is_set, …)")
        for key in ("above_value", "below_value", "differs_from"):
            if key in cond:
                if not (isinstance(cond[key], str) and REF.fullmatch(cond[key])):
                    raise PlaybookError(f"{where}.{key}: a value's name")
                names.known(f"{where}.{key}", cond[key])
        if "is_one_of" in cond:
            listed = cond["is_one_of"]
            if not isinstance(listed, list) or not all(
                isinstance(v, str | int | float) and not isinstance(v, bool) for v in listed
            ):
                raise PlaybookError(f"{where}.is_one_of: a list of texts or numbers")
            strings(f"{where}.is_one_of", [str(v) for v in listed], most=20, longest=64)
        if "is_set" in cond and not isinstance(cond["is_set"], bool):
            raise PlaybookError(f"{where}.is_set: true or false")
        for key in ("is", "is_not"):
            if key in cond and (
                not isinstance(cond[key], str | int | float) or isinstance(cond[key], bool)
            ):
                raise PlaybookError(f"{where}.{key}: a text or a number")
    else:
        if on_value or "by" in cond:
            raise PlaybookError(f"{where}.{(on_value or ['by'])[0]}: goes with `value`")
        if ("above" in cond or "below" in cond) != ("number_after" in cond):
            raise PlaybookError(f"{where}: number_after goes with above or below")


def _command(where: str, command: Any, names: Names) -> None:
    if not isinstance(command, str):
        raise PlaybookError(f"{where}: a text")
    names.check(where, command)
    try:
        commands.check(re.sub(r"\{[^{}]*\}", "x", command), "root")
    except commands.CommandError as exc:
        raise PlaybookError(f"{where}: {exc}") from exc


def _given(where: str, given: Any, names: Names, longest: int, named: re.Pattern[str]) -> None:
    """The inputs a step gives: texts, which may name a value, and numbers."""
    given = keys(where, given, set(given) if isinstance(given, dict) else set())
    for name, value in given.items():
        if not named.match(name):
            raise PlaybookError(f"{where}: {name!r} is not an input's name")
        if isinstance(value, str):
            names.check(f"{where}.{name}", text(f"{where}.{name}", value, longest))
        elif not isinstance(value, int | float) or isinstance(value, bool):
            raise PlaybookError(f"{where}.{name}: a text or a number")


def _action(where: str, do: Any, names: Names) -> str:
    do = keys(where, do, set(ACTIONS))
    if len(do) != 1:
        raise PlaybookError(f"{where}: exactly one of {', '.join(ACTIONS)}")
    action, args = next(iter(do.items()))
    action = str(action)
    at = f"{where}.{action}"
    host = {"host"}
    if action == "reach":
        args = keys(at, args, host)
    elif action == "ping":
        args = keys(at, args, host | {"count"})
        bounded(at, args, "count", 1, probes.MAX_COUNT)
    elif action == "trace":
        args = keys(at, args, host | {"max_hops", "probes"})
        bounded(at, args, "max_hops", 1, probes.MAX_HOPS)
        bounded(at, args, "probes", 1, probes.MAX_PROBES)
    elif action == "ssh":
        args = keys(at, args, host | {"command", "mode"}, {"command"})
        _command(f"{at}.command", args["command"], names)
        if args.get("mode", "exec") not in ("exec", "shell"):
            raise PlaybookError(f"{at}.mode: exec or shell")
    elif action == "snmp_get":
        args = keys(at, args, host | {"oids"}, {"oids"})
        oids = strings(f"{at}.oids", args["oids"], most=20, longest=200)
        if not oids or not all(re.fullmatch(r"\.?\d+(\.\d+){1,127}", o) for o in oids):
            raise PlaybookError(f"{at}.oids: numeric OIDs")
    elif action == "fetch":
        args = keys(at, args, host | {"path"}, {"path"})
        if not names.check(f"{at}.path", text(f"{at}.path", args["path"], 250)):
            raise PlaybookError(f"{at}.path: not empty")
        if not references(args["path"]):  # one a value fills is checked when it runs
            try:
                casefiles.clean_path(args["path"])
            except casefiles.FileError as exc:
                raise PlaybookError(f"{at}.{exc}") from None
    elif action == "plugin":
        args = keys(at, args, {"use", "action", "inputs"}, {"use", "action"})
        if not (isinstance(args["use"], str) and _PLUGIN.fullmatch(args["use"])):
            raise PlaybookError(f"{at}.use: the name a plugin goes by, as in telegram")
        if not (isinstance(args["action"], str) and _PLUGIN_ACTION.fullmatch(args["action"])):
            raise PlaybookError(f"{at}.action: one of the plugin's actions")
        _given(f"{at}.inputs", args.get("inputs", {}), names, 4000, _PLUGIN_ACTION)
    else:
        args = keys(at, args, {"id", "inputs"}, {"id"})
        if not isinstance(args["id"], int) or isinstance(args["id"], bool) or args["id"] < 1:
            raise PlaybookError(f"{at}.id: a routine's id")
        _given(f"{at}.inputs", args.get("inputs", {}), names, 200, NAME)
    if "host" in args:
        names.check(f"{at}.host", text(f"{at}.host", args["host"], 253))
    return action


def _until(where: str, raw: Any, action: str | None, names: Names) -> None:
    """Ask again until the answer says so: a measurement takes its time (ADR #594)."""
    if action not in REPEATED:
        raise PlaybookError(f"{where}: only a step that reads ({', '.join(REPEATED)}) asks again")
    raw = keys(where, raw, {"if", "every_s", "for_s"}, {"if"})
    _condition(f"{where}.if", raw["if"], names)
    asked = [raw["if"], *raw["if"].get("any", ())]
    if any({"value", "within"} & set(cond) for cond in asked):
        raise PlaybookError(f"{where}.if: it tests the answer, not a value")
    bounded(where, raw, "every_s", *EVERY_S)
    bounded(where, raw, "for_s", *FOR_S)


def step(name: str, raw: Any, names: Names, all_steps: set[str]) -> list[str]:
    """One step, checked; the steps its branches go to."""
    where = f"steps.{name}"
    if not isinstance(raw, dict):
        raise PlaybookError(f"{where}: an object")
    if "end" in raw:
        return _end(where, raw, names)
    found = keys(where, raw, {"do", "until", "next", "note", "save", "keep"}, {"next"})
    action = _action(f"{where}.do", found["do"], names) if "do" in found else None
    if "save" in found:
        if action is None:
            raise PlaybookError(f"{where}.save: a step that does nothing has nothing to save")
        saves(f"{where}.save", found["save"], action, names)
    if "keep" in found:
        keeps(f"{where}.keep", found["keep"], action, names)
    if "until" in found:
        _until(f"{where}.until", found["until"], action, names)
    branches = found["next"]
    if not isinstance(branches, list) or not 1 <= len(branches) <= 8:
        raise PlaybookError(f"{where}.next: one to eight branches")
    targets = []
    for i, branch in enumerate(branches):
        branch = keys(f"{where}.next[{i}]", branch, {"if", "go"}, {"go"})
        if "if" in branch:
            _condition(f"{where}.next[{i}].if", branch["if"], names)
        elif i != len(branches) - 1:
            raise PlaybookError(f"{where}.next[{i}]: only the last branch may have no `if`")
        if branch["go"] not in all_steps:
            raise PlaybookError(f"{where}.next[{i}].go: no step {branch['go']!r}")
        targets.append(branch["go"])
    if "if" in branches[-1]:
        raise PlaybookError(f"{where}.next: the last branch is the default, with no `if`")
    return targets


def _end(where: str, step: dict[str, Any], names: Names) -> list[str]:
    kind = step["end"]
    said = {"note", "result", "summary", "recommend"}
    if kind == "resolve":
        keys(
            where, step, {"end", "cause", "solution", "clear_alarms"} | said, {"cause", "solution"}
        )
        if step["cause"] not in cases.CAUSES:
            raise PlaybookError(f"{where}.cause: one of {', '.join(cases.CAUSES)}")
        if not isinstance(step.get("clear_alarms", False), bool):
            raise PlaybookError(f"{where}.clear_alarms: true or false")
    elif kind == "pending":
        keys(where, step, {"end", "status", "next_update_in_s", "update"} | said, {"status"})
        if step["status"] not in cases.PENDING:
            raise PlaybookError(f"{where}.status: one of {', '.join(sorted(cases.PENDING))}")
        wait = step.get("next_update_in_s", 3600)
        if not isinstance(wait, int) or not 300 <= wait <= 7 * 86400:
            raise PlaybookError(f"{where}.next_update_in_s: 300 to 604800")
        if "update" not in step:
            raise PlaybookError(f"{where}: 'update' is required")
        update = keys(f"{where}.update", step["update"], set(cases.TEXT_FIELDS) - {"solution"})
        for name, said in update.items():
            limit = cases.FIELD_LIMITS[name][1]
            names.check(f"{where}.update.{name}", text(f"{where}.update.{name}", said, limit))
    elif kind == "queue":
        keys(where, step, {"end"} | said)
    elif kind == "report":
        keys(where, step, {"end"} | said, {"result", "summary"})
    else:
        raise PlaybookError(f"{where}.end: one of {', '.join(ENDS)}")
    if "result" in step and not (isinstance(step["result"], str) and NAME.match(step["result"])):
        raise PlaybookError(f"{where}.result: a short code — lower-case letters, digits and _")
    for key, longest in (("note", 2000), ("solution", 2000), ("summary", 600), ("recommend", 600)):
        if key in step:
            names.check(f"{where}.{key}", text(f"{where}.{key}", step[key], longest))
    return []

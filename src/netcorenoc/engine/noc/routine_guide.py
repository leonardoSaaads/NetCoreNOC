"""How to write a routine, as an agent asks for it before it writes one (ADR #533).

`GET /api/noc/playbooks/guide` answers :func:`guide`: every action with its arguments, the fields
it reports and whether it needs a credential; every test, capture and end; the limits; and the
examples (`routine_examples.py`). Built from the validator's own tables, so it cannot drift from
what `playbook.validate` accepts; the examples are validated by the tests.

Pure.
"""

from __future__ import annotations

import json
from typing import Any

from netcorenoc.engine.noc import casefiles, cases, playbook, probes, routine_eval, routine_steps
from netcorenoc.engine.noc.routine_advice import ON_DEMAND_S
from netcorenoc.engine.noc.routine_examples import EXAMPLES
from netcorenoc.engine.noc.routine_walk import MAX_DEPTH

__all__ = ["guide", "lint"]

_ACTIONS: dict[str, dict[str, Any]] = {
    "ping": {
        "credential": False,
        "args": {"host": "default {ip}", "count": f"1 to {probes.MAX_COUNT}, default 3"},
        "about": "ICMP echo from the appliance: does the host answer, with what loss and delay",
    },
    "trace": {
        "credential": False,
        "args": {
            "host": "default {ip}",
            "max_hops": f"1 to {probes.MAX_HOPS}, default 20",
            "probes": f"1 to {probes.MAX_PROBES} per hop, default 3",
        },
        "about": "the path hop by hop, as mtr reports it, and the hop where it starts to lose "
        "packets or slows down the most (degraded, worst_hop, worst_why)",
    },
    "reach": {
        "credential": True,
        "args": {"host": "default {ip}"},
        "about": "a TCP connection to the port of the host's credential: is its management up",
    },
    "ssh": {
        "credential": True,
        "args": {
            "host": "default {ip}",
            "command": "one read-only command; {name} fills a plain value",
            "mode": "exec (default) or shell, for devices with no exec channel",
        },
        "about": "a read-only command with the vault's credential for the host (the run's "
        "customer's, or one for every customer). A measurement — otdr-start, ping — needs a "
        "credential whose access level is diagnostic",
    },
    "snmp_get": {
        "credential": True,
        "args": {"host": "default {ip}", "oids": "numeric OIDs, at most 20"},
        "about": "SNMP GET with the host's SNMP credential; save each with {'oid': '…'}",
    },
    "fetch": {
        "credential": True,
        "args": {
            "host": "default {ip}",
            "path": "the file on the device; {name} fills a plain value",
        },
        "about": "a file of any kind — log, configuration, backup, capture, picture, OTDR trace — "
        "by SFTP with the host's SFTP or SSH credential, put in the case (at most "
        f"{casefiles.MAX_BYTES // (1024 * 1024)} MiB; no program, no key file). Of a trace: "
        "end_km (where the fibre ends), loss_db, worst_km, worst_loss_db. Of a RADIUS file "
        "(FreeRADIUS detail, radacct or log, accel-ppp log): online, peak, ended, refused, "
        "unanswered, and its worst moment: lost, lost_place, lost_cause, back",
    },
    "plugin": {
        "credential": False,
        "args": {
            "use": "the plugin's name, as its customer's page and noc_list_plugins say it",
            "action": "one it was released to do",
            "inputs": "what the action takes; {name} fills any value",
        },
        "about": "an action of one of the plugins of the customer the run is for: what SSH, SNMP "
        "and ping do not reach. Its fields are the answer's own top values, by name",
    },
    "routine": {
        "credential": False,
        "args": {"id": "the routine's id", "inputs": "its inputs; {name} fills any value"},
        "about": f"call another routine and branch on its result (at most {MAX_DEPTH} deep); "
        "its fields are result, end, summary and every value it saved",
    },
}

_TESTS = {
    "on the answer": {
        "ok": "true or false — did the action succeed",
        "contains": "a phrase in the answer (case-insensitive); {name} fills a plain value",
        "not_contains": "a phrase not in the answer",
        "number_after": "the number after a label, with above and/or below",
        "vendor": "the case's vendor",
    },
    "on a value": {
        "value": "the value's name (an input, a saved value or step.field), with one or more of:",
        "is": "equal (numbers as numbers, text ignoring case)",
        "is_not": "not equal",
        "is_one_of": "one of a list",
        "has": "holds a phrase",
        "above / below": "a number above or below",
        "is_set": "true when the run has the value, false when it has not",
        "above_value / below_value / differs_from": "compared with another value, beyond `by`",
        "within": "true or false — the reading was inside the limits it was saved with",
    },
    "on the readings": {
        "within": "true or false, with no `value`: every reading the routine took so far (the last "
        "of each) is inside its limits. A reading the device did not give is neither",
    },
    "any": "a list of tests, one of which must hold (one level)",
}

_CAPTURES = {
    "after": "the word after a label: {'after': 'LinkStatus'} on 'LinkStatus : DOWN' → DOWN",
    "number_after": "the number after a label: {'number_after': 'Rx Power'} → -40.1",
    "line_with": "the whole line holding a phrase",
    "count": "how many times a phrase occurs",
    "field": "one of the step's fields: {'field': 'worst_hop'}",
    "oid": "an SNMP value: {'oid': '1.3.6.1.2.1.2.2.1.8.3'}",
}

_READING = {
    "label": "what the case calls it: 'OSNR'",
    "unit": "dB, dBm, km…",
    "scale": "the device's number times this: 0.1 for a value in tenths",
    "min / max": "the limits it must keep: a number, or the name of an input. With any of these "
    "a saved number is a reading: the case shows it with its limits and how it moved",
}

_KEEP = {
    "as": "the file's name: '{host}.conf'. The same name from the same device each time is what "
    "lets the case show what changed",
    "mark": "phrases to look for: the case shows their lines first and counts them ({step.marked})",
    "hide": "phrases after which the rest of the line is hidden, beside the passwords and keys "
    "every text loses",
    "about": "on an ssh, fetch or plugin step: the whole answer is a file of the case, which "
    "{step.file} gives to a plugin's input of type file",
}

_ENDS = {
    "report": "the answer to whoever called it: result (a short code) and summary (required), "
    "recommend (the next step)",
    "queue": "the case goes to the NOC queue with the note",
    "pending": f"the case waits on one of {', '.join(sorted(cases.PENDING))} with a customer "
    "update",
    "resolve": f"the case is resolved with a cause ({', '.join(cases.CAUSES)}) and a solution",
}


def guide() -> dict[str, Any]:
    """Everything a routine may say, and some that work."""
    return {
        "shape": {
            "name": "1 to 80 characters (required)",
            "description": "what it checks and when to call it — callers read it",
            "inputs": "its parameters: {name: {type, description, required, default}}",
            "match": "optional — vendors, interfaces (how their name starts: Optics, Ots), "
            "trap_oids, severities: it runs on its own on matching cases (every input then needs "
            "a default), on the first alarm of that vendor and interface; without it, it is a "
            "tool, run on demand on the element of the probable root",
            "on_demand": "optional — true: it waits to be asked, and `match` still says which "
            "cases it is for and the alarm it works on",
            "timeout_s": f"{playbook.TIMEOUT_RANGE[0]} to {playbook.TIMEOUT_RANGE[1]}, default "
            f"300 (on demand at most {ON_DEMAND_S})",
            "start": "the first step's name (required)",
            "steps": f"1 to {playbook.MAX_STEPS}: {{name: step}} — a step acts and branches "
            "(do, until, save, next) or ends (end)",
        },
        "values": {
            "built_in": "the case's element and alarm (none without a case): ip, vendor, "
            "interface (Optics0/0/0/1), port (its place alone, 0/0/0/1), index (its ifIndex), "
            "entity (the part the alarm is of)",
            "inputs": f"types: {', '.join(routine_steps.INPUT_TYPES)}; a default may name one of "
            "the case's values",
            "fields": {
                k: sorted(v | routine_eval.COMMON_FIELDS) for k, v in routine_eval.FIELDS.items()
            },
            "placeholders": "{name} or {step.field}; into a command or a test only a plain value "
            "goes (letters, digits and . / : _ -), into a summary or note any value, cut to "
            f"{routine_eval.VALUE_TEXT} characters",
        },
        "actions": _ACTIONS,
        "save": _CAPTURES,
        "readings": _READING,
        "keep": _KEEP,
        "until": "on a step that reads: {if, every_s, for_s} — ask again until the answer passes "
        "the test, as a measurement takes its time. Only the last answer is recorded, and `ok` is "
        "false when the time ran out",
        "next": "one to eight branches {if, go}; the first whose test holds is taken; the last "
        "has no `if` (the default)",
        "tests": _TESTS,
        "ends": _ENDS,
        "rules": [
            "Every command read-only: it is checked when the routine is stored and when it runs.",
            "Every branch reaches an end; no cycle; every step reachable from start.",
            "A routine calls only routines its author may read, at or below its tier, of its "
            "customer or of every customer.",
            "Check a draft with noc_check_playbook before storing it, with the `customer_id` and "
            "`tier` it will be stored with: a routine for every customer may not call one that is "
            "a single customer's. Replacing a routine keeps its customer and tier unless given.",
            "A plugin step is looked for among the plugins of the case's customer: a routine for "
            "every customer uses each one's own, and fails (`ok` false) where there is none.",
            "Send the tree once: the check keeps it as your draft (`draft_id`). Fix it with "
            "`draft_id` and a `patch` (JSON merge patch: only what changes, null removes a member, "
            "an array is replaced whole) and store it with `draft_id`. Change a routine from its "
            "`playbook_id` and a `patch`.",
            "A step's `detail` is its one-line status (`exit 0`, `3/3 answered`), never the "
            "device's answer: test the answer with `contains`, or `save` a value from it and test "
            "that value.",
        ],
        "examples": EXAMPLES,
    }


#: Actions whose answer is a device's text — what a test means to read, never their `detail`.
_ANSWERED = frozenset({"ssh", "snmp_get", "plugin"})


def _conditions(cond: Any) -> list[dict[str, Any]]:
    """A test and every test inside its ``any``."""
    if not isinstance(cond, dict):
        return []
    return [cond, *(c for inner in cond.get("any") or [] for c in _conditions(inner))]


def lint(document: dict[str, Any]) -> list[str]:
    """What a valid routine says that is almost surely not meant (ADR #533). Seen live: an agent
    tested ``read.detail`` for ``LinkStatus : DOWN`` — the step's status line, not the device's
    answer — so the routine could never report the link down. Warnings, never a refusal."""
    steps = document.get("steps") or {}
    does = {
        name: next(iter(step["do"]))
        for name, step in steps.items()
        if isinstance(step, dict) and isinstance(step.get("do"), dict) and step["do"]
    }
    out = []
    for name, step in steps.items():
        for i, branch in enumerate((step.get("next") or []) if isinstance(step, dict) else []):
            for cond in _conditions(branch.get("if") if isinstance(branch, dict) else None):
                owner, _, field = str(cond.get("value", "")).partition(".")
                if field == "detail" and does.get(owner) in _ANSWERED:
                    out.append(
                        f"steps.{name}.next[{i}]: {owner}.detail is the step's one-line status, "
                        f"not the device's answer — {_instead(cond, owner == name)}"
                    )
    return out


def _instead(cond: dict[str, Any], own: bool) -> str:
    """What to write in its place (ADR #533, F171): seen live, an agent told only "use `contains`"
    reported the warnings and left them; the test to write is named for it."""
    if own and isinstance(cond.get("has"), str):
        return f'write {{"contains": {json.dumps(cond["has"])}}} in its place'
    return "test the answer with `contains`, or `save` a value from it and test that"

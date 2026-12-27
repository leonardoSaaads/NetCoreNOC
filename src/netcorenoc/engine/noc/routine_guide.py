"""How to write a routine, as an agent asks for it before it writes one (ADR #533).

`GET /api/noc/playbooks/guide` answers :func:`guide`: every action with its arguments, the fields
it reports and whether it needs a credential; every test, capture and end; the limits; and four
examples — the owner's own (a Zayo circuit on XCVR 32), a ping before SSH, two devices compared,
and a routine built from another. Built from the validator's own tables, so it cannot drift from
what `playbook.validate` accepts; the examples are validated by the tests.

Pure.
"""

from __future__ import annotations

import json
from typing import Any

from netcorenoc.engine.noc import cases, playbook, probes, routine_eval, routine_steps
from netcorenoc.engine.noc.routine_walk import MAX_DEPTH, ON_DEMAND_S

__all__ = ["EXAMPLES", "guide", "lint"]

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
        "customer's, or one for every customer)",
    },
    "snmp_get": {
        "credential": True,
        "args": {"host": "default {ip}", "oids": "numeric OIDs, at most 20"},
        "about": "SNMP GET with the host's SNMP credential; save each with {'oid': '…'}",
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

_ENDS = {
    "report": "the answer to whoever called it: result (a short code) and summary (required), "
    "recommend (the next step)",
    "queue": "the case goes to the NOC queue with the note",
    "pending": f"the case waits on one of {', '.join(sorted(cases.PENDING))} with a customer "
    "update",
    "resolve": f"the case is resolved with a cause ({', '.join(cases.CAUSES)}) and a solution",
}

#: The owner's own example (ADR #533): a Zayo circuit on a Ciena's XCVR, Jacksonville to Fargo.
ZAYO_PORT: dict[str, Any] = {
    "name": "Zayo circuit port check",
    "description": "Reads a transceiver port and says whether the circuit on it is down. "
    "Call with the device and the XCVR number.",
    "inputs": {
        "host": {"type": "host", "description": "the device", "default": "{ip}"},
        "xcvr": {"type": "number", "description": "the transceiver (XCVR) number"},
        "circuit": {
            "type": "text",
            "description": "the circuit ID",
            "default": "FBDK/249935/002/ZFS",
        },
    },
    "start": "read",
    "steps": {
        "read": {
            "do": {"ssh": {"host": "{host}", "command": "xcvrs show xcvr {xcvr}"}},
            "save": {"admin": {"after": "AdminState"}, "link": {"after": "LinkStatus"}},
            "next": [
                {"if": {"ok": False}, "go": "no_access"},
                {"if": {"value": "admin", "is": "DOWN"}, "go": "admin_down"},
                {"if": {"value": "link", "is": "DOWN"}, "go": "link_down"},
                {"if": {"value": "link", "is": "UP"}, "go": "link_up"},
                {"go": "unread"},
            ],
        },
        "link_down": {
            "end": "report",
            "result": "link_down",
            "summary": "Circuit {circuit} down: XCVR {xcvr} AdminState {admin}, LinkStatus {link}.",
            "recommend": "Contact Zayo by email (read the customer's Work Contact for Zayo).",
        },
        "admin_down": {
            "end": "report",
            "result": "admin_down",
            "summary": "XCVR {xcvr} is administratively down: someone shut it.",
            "recommend": "Ask the customer whether the shutdown was planned.",
        },
        "link_up": {
            "end": "report",
            "result": "link_up",
            "summary": "Circuit {circuit} up: XCVR {xcvr} LinkStatus {link}.",
        },
        "unread": {
            "end": "report",
            "result": "unread",
            "summary": "XCVR {xcvr} answered without a LinkStatus: read it yourself.",
        },
        "no_access": {
            "end": "report",
            "result": "no_access",
            "summary": "Could not read XCVR {xcvr} on {host}: {read.detail}.",
            "recommend": "Check the credential, or set the case pending_device_access.",
        },
    },
}

#: Ping first; SSH only when the device answers — no credential spent on a dead path.
PING_THEN_PORT: dict[str, Any] = {
    "name": "Reachability, then the port",
    "description": "Pings the device, traces the path when it does not answer, and reads the "
    "port when it does.",
    "inputs": {
        "host": {"type": "host", "description": "the device", "default": "{ip}"},
        "port": {"type": "text", "description": "the port, as the device names it"},
    },
    "start": "ping",
    "steps": {
        "ping": {
            "do": {"ping": {"host": "{host}", "count": 3}},
            "next": [{"if": {"ok": True}, "go": "port"}, {"go": "path"}],
        },
        "path": {
            "do": {"trace": {"host": "{host}"}},
            "next": [
                {"if": {"value": "path.degraded", "is": "yes"}, "go": "lost_on_the_way"},
                {"go": "unreachable"},
            ],
        },
        "port": {
            "do": {"ssh": {"host": "{host}", "command": "show interface {port}"}},
            "next": [{"if": {"contains": "down"}, "go": "port_down"}, {"go": "port_up"}],
        },
        "lost_on_the_way": {
            "end": "report",
            "result": "path_loss",
            "summary": "{host} does not answer; the path loses packets from hop "
            "{path.worst_hop_ttl} ({path.worst_hop}): {path.worst_why}.",
        },
        "unreachable": {
            "end": "report",
            "result": "unreachable",
            "summary": "{host} does not answer ping; the trace stops at {path.last_hop}.",
            "recommend": "Set the case pending_connectivity.",
        },
        "port_down": {"end": "report", "result": "port_down", "summary": "Port {port} is down."},
        "port_up": {"end": "report", "result": "port_up", "summary": "Port {port} is up."},
    },
}

#: Two devices, one answer: the optical power read at both ends of a span, compared.
COMPARE_ENDS: dict[str, Any] = {
    "name": "Compare both ends of a span",
    "description": "Reads the receive power at both ends of a link and says which side is low.",
    "inputs": {
        "a": {"type": "host", "description": "the A end", "default": "{ip}"},
        "b": {"type": "host", "description": "the B end"},
        "port": {"type": "text", "description": "the port on both ends"},
    },
    "start": "side_a",
    "steps": {
        "side_a": {
            "do": {"ssh": {"host": "{a}", "command": "show xcvr status port {port}"}},
            "save": {"rx_a": {"number_after": "Rx Power"}},
            "next": [{"go": "side_b"}],
        },
        "side_b": {
            "do": {"ssh": {"host": "{b}", "command": "show xcvr status port {port}"}},
            "save": {"rx_b": {"number_after": "Rx Power"}},
            "next": [
                {"if": {"value": "rx_a", "below_value": "rx_b", "by": 3}, "go": "a_low"},
                {"if": {"value": "rx_b", "below_value": "rx_a", "by": 3}, "go": "b_low"},
                {"go": "even"},
            ],
        },
        "a_low": {
            "end": "report",
            "result": "a_low",
            "summary": "{a} receives {rx_a} dBm, {b} {rx_b} dBm: the fault is toward {a}.",
        },
        "b_low": {
            "end": "report",
            "result": "b_low",
            "summary": "{b} receives {rx_b} dBm, {a} {rx_a} dBm: the fault is toward {b}.",
        },
        "even": {
            "end": "report",
            "result": "even",
            "summary": "Both ends receive alike ({rx_a} / {rx_b} dBm).",
        },
    },
}

#: A tree built from a tree already written: routine 12 (say, the Zayo port check) as one step.
REUSE: dict[str, Any] = {
    "name": "Zayo LOS on its own",
    "description": "Runs on a Ciena loss-of-signal alarm: checks the port through the Zayo "
    "routine, and queues the case with its answer.",
    "match": {"vendors": ["ciena"], "severities": ["critical", "major"]},
    "inputs": {"xcvr": {"type": "number", "description": "the XCVR", "default": "32"}},
    "start": "port",
    "steps": {
        "port": {
            "do": {"routine": {"id": 12, "inputs": {"host": "{ip}", "xcvr": "{xcvr}"}}},
            "next": [
                {"if": {"value": "port.result", "is": "link_down"}, "go": "carrier"},
                {"go": "look"},
            ],
        },
        "carrier": {"end": "queue", "note": "{port.summary} Next: contact Zayo by email."},
        "look": {"end": "queue", "note": "Automated checks: {port.summary}"},
    },
}

EXAMPLES: dict[str, dict[str, Any]] = {
    "zayo_port_down": ZAYO_PORT,
    "ping_then_port": PING_THEN_PORT,
    "compare_two_devices": COMPARE_ENDS,
    "reuse_a_routine": REUSE,
}


def guide() -> dict[str, Any]:
    """Everything a routine may say, and four that work."""
    return {
        "shape": {
            "name": "1 to 80 characters (required)",
            "description": "what it checks and when to call it — callers read it",
            "inputs": "its parameters: {name: {type, description, required, default}}",
            "match": "optional — vendors, trap_oids, severities: it runs on its own on matching "
            "cases (every input then needs a default); without it, it is a tool, run on demand",
            "timeout_s": f"{playbook.TIMEOUT_RANGE[0]} to {playbook.TIMEOUT_RANGE[1]}, default "
            f"300 (on demand at most {ON_DEMAND_S})",
            "start": "the first step's name (required)",
            "steps": f"1 to {playbook.MAX_STEPS}: {{name: step}} — a step acts and branches "
            "(do, save, next) or ends (end)",
        },
        "values": {
            "built_in": "ip, entity, vendor — the case's element (none without a case)",
            "inputs": f"types: {', '.join(routine_steps.INPUT_TYPES)}; a default may name ip, "
            "entity, vendor",
            "fields": {
                k: sorted(v | routine_eval.COMMON_FIELDS) for k, v in routine_eval.FIELDS.items()
            },
            "placeholders": "{name} or {step.field}; into a command or a test only a plain value "
            "goes (letters, digits and . / : _ -), into a summary or note any value, cut to "
            f"{routine_eval.VALUE_TEXT} characters",
        },
        "actions": _ACTIONS,
        "save": _CAPTURES,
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

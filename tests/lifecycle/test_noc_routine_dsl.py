"""Routines as tools (ADR #533): probes with no credential, inputs, values, tests, and the guide.

Pure: the ICMP socket is a fake wire on a fake clock, so the path report is exact; the validator
and the run's values are exercised on the owner's own example — a Zayo circuit on XCVR 32.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

import pytest

from netcorenoc.engine.noc import (
    commands,
    pathreport,
    playbook,
    probes,
    routine_eval,
    routine_examples,
    routine_guide,
)
from netcorenoc.engine.noc.playbook import PlaybookError

TARGET = "192.0.2.10"
#: What one probe gets back: its kind, who answered, after how many milliseconds — or nothing.
Answer = tuple[str, str, float] | None


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


class Wire:
    """An ICMP socket that answers each probe as ``answer(seq, ttl)`` says, on ``clock``."""

    def __init__(self, clock: Clock, answer: Callable[[int, int | None], Answer]) -> None:
        self.clock, self.answer = clock, answer
        self.pending: list[tuple[int, Answer]] = []
        self.closed = False

    def send(self, seq: int, ttl: int | None) -> None:
        self.pending.append((seq, self.answer(seq, ttl)))

    def wait(self, seconds: float) -> tuple[str, int, str] | None:
        seq, got = self.pending.pop(0) if self.pending else (0, None)
        if got is None:
            self.clock.t += seconds
            return None
        kind, address, ms = got
        self.clock.t += ms / 1000.0
        return kind, seq, address

    def close(self) -> None:
        self.closed = True


async def test_ping_counts_the_answers_and_their_round_trips() -> None:
    clock = Clock()
    wire = Wire(clock, lambda seq, _ttl: None if seq == 2 else ("reply", TARGET, 4.0 * seq))
    out = await probes.ping(TARGET, count=3, wire=lambda _a: wire, clock=clock)
    values = dict(out.values)
    assert out.ok and out.action == "ping" and out.detail == "2/3 answered"
    assert values["sent"] == "3" and values["received"] == "2"
    assert values["loss_pct"] == "33.3" and values["rtt_min_ms"] == "4.0"
    assert values["rtt_max_ms"] == "12.0" and wire.closed, "the socket is always closed"


async def test_a_ping_nobody_answers_is_not_ok_and_takes_no_longer_than_asked() -> None:
    clock = Clock()
    out = await probes.ping(
        TARGET, count=5, timeout=2.5, wire=lambda _a: Wire(clock, lambda *_: None), clock=clock
    )
    assert not out.ok and dict(out.values)["received"] == "0"
    assert clock.t - 1000.0 <= 2.5 + probes.PROBE_WAIT_S, "bounded by the caller's time"


async def test_the_trace_names_the_hop_where_the_round_trip_jumps() -> None:
    clock = Clock()
    hops = {1: ("hop", "10.0.0.1", 2.0), 2: ("hop", "10.0.0.2", 40.0), 3: ("reply", TARGET, 41.0)}
    wire = Wire(clock, lambda _seq, ttl: hops[int(ttl or 0)])
    out = await probes.trace(TARGET, probes=1, wire=lambda _a: wire, clock=clock)
    values = dict(out.values)
    assert out.ok and out.detail == "reached in 3 hops"
    assert values["reached"] == "yes" and values["last_hop"] == TARGET
    assert values["degraded"] == "yes" and values["worst_hop"] == "10.0.0.2"
    assert values["worst_hop_ttl"] == "2" and "+38.0 ms" in values["worst_why"]
    assert "10.0.0.2" in out.output and "LOSS%" in out.output, "mtr's table"


async def test_the_trace_names_the_hop_from_which_packets_are_lost_to_the_end() -> None:
    clock = Clock()

    def answer(seq: int, ttl: int | None) -> Answer:
        if ttl == 1:
            return "hop", "10.0.0.1", 1.0
        lost = seq % 2 == 0  # every other probe from hop 2 on
        return None if lost else ("hop" if ttl == 2 else "reply", f"10.0.0.{ttl}", 3.0)

    out = await probes.trace(TARGET, probes=2, wire=lambda _a: Wire(clock, answer), clock=clock)
    values = dict(out.values)
    assert values["worst_hop_ttl"] == "2" and values["worst_why"] == "loss from here to the end"
    assert values["worst_hop_loss_pct"] == "50.0"


async def test_a_path_with_no_jump_worth_naming_is_not_degraded() -> None:
    clock = Clock()
    hops = {1: ("hop", "10.0.0.1", 2.0), 2: ("reply", TARGET, 3.0)}
    out = await probes.trace(
        TARGET,
        probes=1,
        wire=lambda _a: Wire(clock, lambda _s, ttl: hops[int(ttl or 0)]),
        clock=clock,
    )
    assert dict(out.values)["degraded"] == "no" and "worst_hop" not in dict(out.values)


async def test_a_trace_into_silence_gives_up_after_a_few_silent_hops() -> None:
    """Seen live: a black-holed path spent the whole minute waiting on hops that never answer."""
    clock = Clock()

    def answer(_seq: int, ttl: int | None) -> Answer:
        return ("hop", "10.0.0.1", 1.0) if ttl == 1 else None

    out = await probes.trace(
        TARGET, max_hops=20, probes=3, wire=lambda _a: Wire(clock, answer), clock=clock
    )
    values = dict(out.values)
    assert not out.ok and out.detail == f"not reached ({1 + probes.SILENT_HOPS} hops)"
    assert values["reached"] == "no" and values["last_hop"] == "10.0.0.1"
    waited = clock.t - 1000.0
    assert waited <= probes.SILENT_HOPS * 3 * probes.PROBE_WAIT_S + 1, waited


@pytest.mark.parametrize("host", ["224.0.0.1", "0.0.0.0", "255.255.255.255", "a b", "-x", ""])
async def test_a_target_the_appliance_will_not_probe(host: str) -> None:
    out = await probes.ping(host, wire=lambda _a: pytest.fail("never opened"))
    assert not out.ok and out.detail.startswith("host:")


async def test_no_icmp_for_this_group_is_said_plainly() -> None:
    def refuse(_address: str) -> probes.Wire:
        raise PermissionError

    out = await probes.trace(TARGET, wire=refuse)
    assert not out.ok and "ping_group_range" in out.detail


def test_a_report_of_no_hops() -> None:
    text, values = pathreport.report([], False)
    assert "HOP" in text and values["reached"] == "no" and values["degraded"] == "no"


# --- the owner's example, and the language --------------------------------------------------

ZAYO = routine_examples.ZAYO_PORT
SHOW = "XCVR 32\n  AdminState : UP\n  LinkStatus : DOWN\n  Rx Power   -40.0 dBm\n"


def test_every_example_in_the_guide_is_a_valid_routine() -> None:
    guide = routine_guide.guide()
    for name, document in guide["examples"].items():
        assert playbook.validate(copy.deepcopy(document)), name
    assert set(guide["actions"]) == set(playbook.ACTIONS)
    assert not guide["actions"]["ping"]["credential"] and guide["actions"]["ssh"]["credential"]


def test_the_owners_command_is_read_only() -> None:
    assert commands.check("xcvrs show xcvr 32", "view_only") == "xcvrs show xcvr 32"
    for refused in ("halt show", "xcvrs set xcvr 32", "xcvrs show xcvr 32 ; reload"):
        with pytest.raises(commands.CommandError):
            commands.check(refused, "root")


def test_the_contract_says_what_to_give_and_what_comes_back() -> None:
    contract = playbook.contract(ZAYO)
    assert contract["inputs"]["xcvr"] == {
        "type": "number",
        "description": "the transceiver (XCVR) number",
        "required": True,
    }
    assert not contract["inputs"]["host"]["required"] and not contract["runs_alone"]
    assert {r["result"] for r in contract["results"]} >= {"link_down", "link_up", "no_access"}
    down = next(r for r in contract["results"] if r["result"] == "link_down")
    assert down["end"] == "report" and down["summaries"][0].startswith("Circuit {circuit} down")
    # Two ends that answer the same result are one result, with both summaries (seen live: an
    # agent's routine reported `unreachable` from two ends, and the contract listed it twice).
    twice = {
        "start": "a",
        "steps": {
            "a": {
                "do": {"ping": {"host": "{ip}"}},
                "next": [{"if": {"ok": True}, "go": "b"}, {"go": "c"}],
            },
            "b": {"end": "report", "result": "down", "summary": "one"},
            "c": {"end": "report", "result": "down", "summary": "two"},
        },
    }
    assert playbook.contract(twice)["results"] == [
        {"result": "down", "end": "report", "summaries": ["one", "two"]}
    ]


def test_inputs_take_defaults_from_the_case_and_are_checked_by_type() -> None:
    spec = ZAYO["inputs"]
    base = {"ip": "10.0.0.9"}
    got = routine_eval.inputs(spec, {"xcvr": 32}, base)
    assert got == {"host": "10.0.0.9", "xcvr": "32", "circuit": "FBDK/249935/002/ZFS"}
    with pytest.raises(routine_eval.InputError, match="required"):
        routine_eval.inputs(spec, {}, base)
    with pytest.raises(routine_eval.InputError, match="a number"):
        routine_eval.inputs(spec, {"xcvr": "32; reload"}, base)
    with pytest.raises(routine_eval.InputError, match="no such input"):
        routine_eval.inputs(spec, {"xcvr": 1, "password": "x"}, base)
    with pytest.raises(routine_eval.InputError, match="no case"):
        routine_eval.inputs(spec, {"xcvr": 1}, {}), "no case: the host's default has no value"


def test_what_a_step_saves_and_how_a_branch_reads_it() -> None:
    values: dict[str, str | None] = {"xcvr": "32"}
    for name, how in {"admin": {"after": "AdminState"}, "link": {"after": "LinkStatus"}}.items():
        values[name] = routine_eval.capture(how, SHOW, {}, values)
    assert values["admin"] == "UP" and values["link"] == "DOWN"
    assert routine_eval.capture({"number_after": "Rx Power"}, SHOW, {}, values) == "-40.0"
    assert routine_eval.capture({"line_with": "xcvr {xcvr}"}, SHOW, {}, values) == "XCVR 32"
    assert routine_eval.capture({"count": "status"}, SHOW, {}, values) == "1"
    assert routine_eval.capture({"after": "Nothing"}, SHOW, {}, values) is None

    def holds(cond: dict[str, Any]) -> bool:
        return routine_eval.test(cond, ok=True, output=SHOW, vendor=None, slots=values)

    assert holds({"value": "link", "is": "down"}) and not holds({"value": "link", "is": "UP"})
    assert holds({"value": "admin", "is_one_of": ["UP", "TESTING"]})
    assert holds({"any": [{"value": "link", "is": "UP"}, {"contains": "LinkStatus"}]})
    assert not holds({"value": "missing", "is": "x"}) and holds(
        {"value": "missing", "is_set": False}
    )


def test_two_values_compared_with_a_margin() -> None:
    values: dict[str, str | None] = {"rx_a": "-18.5", "rx_b": "-3.0", "name": "a"}

    def holds(cond: dict[str, Any]) -> bool:
        return routine_eval.test(cond, ok=True, output="", vendor=None, slots=values)

    assert holds({"value": "rx_a", "below_value": "rx_b", "by": 3})
    assert not holds({"value": "rx_a", "below_value": "rx_b", "by": 20})
    assert holds({"value": "rx_a", "differs_from": "rx_b", "by": 10})
    assert not holds({"value": "rx_a", "above": -10}) and holds({"value": "rx_b", "above": -10})
    assert holds({"value": "name", "differs_from": "rx_a"})


def _zayo_with(path: list[str], value: Any) -> dict[str, Any]:
    doc = copy.deepcopy(ZAYO)
    node: Any = doc
    for key in path[:-1]:
        node = node[int(key)] if isinstance(node, list) else node[key]
    node[path[-1]] = value
    return doc


@pytest.mark.parametrize(
    ("path", "value", "says"),
    [
        (["inputs", "ip"], {"type": "host"}, "not ip/entity/vendor"),
        (["inputs", "xcvr", "type"], "port", "one of host, text, number"),
        (
            ["inputs", "host", "default"],
            "{password}",
            "only ip, entity, vendor, port, interface, index",
        ),
        (["steps", "read", "save"], {"xcvr": {"after": "X"}}, "a new lower-case name"),
        (["steps", "read", "save"], {"a": {"field": "loss_pct"}}, "has no field"),
        (["steps", "read", "save"], {"a": {"oid": "1.3.6"}}, "only an snmp_get"),
        (["steps", "read", "do", "ssh", "host"], "{nobody}", "is not the case's ip"),
        (["steps", "read", "next", "1", "if"], {"value": "link"}, "what to test the value for"),
        (["steps", "read", "next", "1", "if"], {"value": "link", "is_one_of": 3}, "a list"),
        (["steps", "read", "next", "1", "if"], {"any": [{"any": [{"ok": True}]}]}, "one level"),
        (["steps", "read", "next", "1", "if"], {"is": "UP"}, "goes with `value`"),
        (["steps", "link_up", "result"], "Link Up!", "a short code"),
        (["steps", "link_up"], {"end": "report", "result": "x"}, "'summary' is required"),
        (["steps", "link_up", "summary"], "{read.loss_pct}", "has no field"),
        (["steps", "read", "do"], {"ping": {"count": 99}}, "count: 1 to 10"),
        (["steps", "read", "do"], {"trace": {"probes": 9}}, "probes: 1 to 5"),
        (["steps", "read", "do"], {"routine": {"id": 0}}, "a routine's id"),
        (["steps", "read", "do"], {"routine": {"id": 3, "inputs": {"X": "1"}}}, "input's name"),
        (["match"], {"vendors": ["ciena"]}, "needs a default"),
    ],
)
def test_what_a_routine_may_not_say(path: list[str], value: Any, says: str) -> None:
    with pytest.raises(PlaybookError, match=says):
        playbook.validate(_zayo_with(path, value))


def test_a_valid_routine_that_tests_a_status_line_for_the_answer_is_warned() -> None:
    """Seen live: an agent tested ``read.detail`` for ``LinkStatus : DOWN`` — valid, never true."""
    for document in routine_examples.EXAMPLES.values():
        assert routine_guide.lint(copy.deepcopy(document)) == []
    status = {"value": "read.detail", "has": "LinkStatus : DOWN"}
    for test in (status, {"any": [{"ok": False}, status]}):
        doc = _zayo_with(["steps", "read", "next", "2", "if"], test)
        assert playbook.validate(copy.deepcopy(doc))
        (warning,) = routine_guide.lint(doc)
        assert warning.startswith("steps.read.next[2]: read.detail is the step's one-line status")
        assert warning.endswith('write {"contains": "LinkStatus : DOWN"} in its place'), (
            "F171: the test to write is named, not only the rule"
        )
    probe = {
        "name": "Reach",
        "start": "ping",
        "steps": {
            "ping": {
                "do": {"ping": {"host": "{ip}"}},
                "next": [
                    {"if": {"value": "ping.detail", "has": " 0% loss"}, "go": "up"},
                    {"go": "down"},
                ],
            },
            "up": {"end": "report", "result": "up", "summary": "It answers."},
            "down": {"end": "report", "result": "down", "summary": "It loses packets."},
        },
    }
    assert playbook.validate(copy.deepcopy(probe)), "a probe's detail is its answer"
    assert routine_guide.lint(probe) == []


def test_a_pending_end_checks_each_field_of_its_update() -> None:
    """A field of a pending end's update was checked with a name the loop had shadowed: every such
    routine failed to store with a TypeError — a 500 — instead of being checked."""
    pending = {
        "end": "pending",
        "status": "pending_fiber_provider",
        "update": {"title": "Circuit {circuit} down"},
    }
    assert playbook.validate(_zayo_with(["steps", "link_down"], pending))
    too_long = {**pending, "update": {"title": "x" * 10_000}}
    with pytest.raises(PlaybookError, match=r"update\.title"):
        playbook.validate(_zayo_with(["steps", "link_down"], too_long))


def test_a_routine_without_match_is_a_tool_and_never_runs_on_its_own() -> None:
    assert not playbook.runs_alone(ZAYO) and playbook.matches(ZAYO, {"vendors": ["x"]})
    assert playbook.callees(routine_examples.REUSE) == [12]
    assert playbook.runs_alone(routine_examples.REUSE)

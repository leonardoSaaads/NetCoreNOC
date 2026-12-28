"""Readings with limits, and a step that waits for its answer (ADR #594), as a routine says them."""

from __future__ import annotations

import copy
from dataclasses import replace
from typing import Any

import pytest

from netcorenoc.engine.noc import playbook, routine_eval, routine_examples, routine_walk
from netcorenoc.engine.noc.playbook import PlaybookError
from netcorenoc.engine.noc.readings import Reading, spelled, told, within

OPTICS = """
         RX Power = -21.40 dBm
         Optical Signal to Noise Ratio = 18.20 dB
PREFEC  BER                                     : 8.78E-04
POSTFEC BER                                     : 0.00E+00
Q-Factor                                        : 9.80 dB
| Span loss |  21.35 | dB |
"""


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("RX Power =", "-21.40"),
        ("Optical Signal to Noise Ratio", "18.20"),
        ("PREFEC BER", "8.78E-04"),
        ("prefec ber", "8.78E-04"),
        ("Q-Factor", "9.80"),
        ("Span loss", "21.35"),
        ("Q-Margin", None),
    ],
)
def test_the_number_after_a_label_as_equipment_prints_it(label: str, expected: str | None) -> None:
    got = routine_eval.capture({"number_after": label}, OPTICS, {}, {})
    assert got == expected


@pytest.mark.parametrize("said", ["N/A", "Not Available", "--", "nan"])
def test_a_value_the_device_did_not_give_is_not_the_next_ones(said: str) -> None:
    """Seen in the lab: with the signal lost, ``OSNR : N/A`` read the number on the next line."""
    output = f"OSNR : {said}\nPre-FEC BER : 1.0E-02\n"
    how = {"number_after": "OSNR", "min": 24}
    got = routine_eval.capture(how, output, {}, {})
    read = routine_eval.reading("osnr", how, got, {})
    assert read is not None and read.value is None and read.state == "unread"


def test_a_reading_keeps_its_limits_and_says_so() -> None:
    how = {"number_after": "x", "label": "OSNR", "unit": "dB", "min": "floor", "max": 40}
    low = routine_eval.reading("osnr", how, "18.2", {"floor": "24"}, host="10.0.0.1")
    assert low is not None and (low.state, low.low, low.high) == ("low", 24.0, 40)
    assert low.said() == "OSNR 18.2 dB, below 24"
    ber = Reading("ber", "Pre-FEC BER", 0.014, high=0.01)
    fine = [Reading("rx", "Receive power", -11.5, "dBm", low=-22), Reading("q", "Q", None)]
    assert told([*fine, low, ber]) == (
        "OSNR 18.2 dB, below 24 · Pre-FEC BER 0.014, above 0.01 · Receive power -11.5 dBm."
    ), "what is wrong first, and nothing about what was not read"
    assert told([]) == ""
    tenths = routine_eval.reading("rx", {"oid": "1.3", "scale": 0.1, "max": 0}, "-214", {})
    assert tenths is not None and tenths.value == -21.4 and tenths.state == "ok"
    assert routine_eval.reading("plain", {"number_after": "x"}, "1", {}) is None
    assert (spelled(8.78e-4), spelled(-21.4), spelled(0)) == ("8.78E-04", "-21.4", "0")


def test_within_is_not_answered_by_what_was_not_read() -> None:
    ok, high = Reading("a", "A", 1.0, high=2), Reading("b", "B", 3.0, high=2)
    gone = Reading("c", "C", None, high=2)
    assert within([ok]) is True
    assert within([ok, high, gone]) is False
    assert within([ok, gone]) is None and within([]) is None


def _changed(change: dict[str, Any], step: str = "wait") -> dict[str, Any]:
    doc = copy.deepcopy(routine_examples.EXAMPLES["otdr_trace"])
    doc["steps"][step].update(change)
    return doc


@pytest.mark.parametrize(
    ("step", "change", "says"),
    [
        ("wait", {"until": {"every_s": 10}}, "until"),
        ("wait", {"until": {"if": {"contains": "x"}, "every_s": 1}}, "every_s"),
        ("wait", {"until": {"if": {"value": "file", "is_set": True}}}, "tests the answer"),
        ("wait", {"save": {"file": {"line_with": "SOR", "min": 1}}}, "no limits"),
        ("trace", {"save": {"e": {"field": "end_km", "min": "nobody"}}}, "nobody"),
        ("trace", {"save": {"e": {"field": "end_km", "scale": 0}}}, "scale"),
        ("trace", {"do": {"fetch": {"path": "/etc/shadow"}}}, "password file"),
        ("scan", {"do": {"routine": {"id": 1}}, "until": {"if": {"ok": True}}}, "only a step that"),
    ],
)
def test_what_a_routine_may_not_say_of_them(step: str, change: dict[str, Any], says: str) -> None:
    with pytest.raises(PlaybookError, match=says):
        playbook.validate(_changed(change, step))


def test_a_step_does_not_speak_for_what_an_earlier_one_found_wrong() -> None:
    """The error rate was fine and the OSNR, read a step before, was not: the case resolved
    itself. A number read again counts as last read; another routine's count for its caller."""
    osnr = Reading("osnr", "OSNR", 21.0, "dB", low=24.0, host="10.0.0.1")
    ber = Reading("ber", "Pre-FEC BER", 1e-4, high=1e-2, host="10.0.0.1")
    run = routine_walk.Run(None, 0, {}, {}, {}, [])
    run.readings += [osnr, ber]
    assert within(routine_walk._so_far(run)) is False
    run.readings.append(replace(osnr, value=27.0))
    assert within(routine_walk._so_far(run)) is True
    run.readings.append(replace(ber, value=0.5, prefix="span/"))
    assert within(routine_walk._so_far(run)) is False
    run.prefix = "span/"
    assert [r.value for r in routine_walk._so_far(run)] == [0.5]

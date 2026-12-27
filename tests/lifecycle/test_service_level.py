"""What a customer's outages come to (ADR #587): the arithmetic a contract is read against.

Each figure here can be done by hand; that is the point of a report a customer will dispute.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from netcorenoc.api.models.sla import OutageIn, SlaGoalIn
from netcorenoc.engine.noc import outage, sla
from netcorenoc.engine.noc.sla import Goal, Outage, SlaError

BRT = ZoneInfo("America/Sao_Paulo")
HOUR = 3600.0
#: A month long over by the time it is asked for: February, 28 days, 672 hours.
FEB, LATER = "2027-02", datetime(2027, 6, 1, tzinfo=BRT).timestamp()


def at(day: int, hour: float = 0.0, month: int = 2) -> float:
    return datetime(2027, month, day, tzinfo=BRT).timestamp() + hour * HOUR


def circuit(number: int = 1, search: str = "", **more: Any) -> dict[str, Any]:
    empty = dict.fromkeys(("a_end", "z_end", "bandwidth", "service", "rfs_date", "cease_date"), "")
    return {"id": number, "designation": f"CKT-{number}", "search": search, **empty, **more}


def month_of(
    circuits: list[dict[str, Any]],
    outages: list[Outage],
    *goals: Goal,
    month: str = FEB,
    now: float = LATER,
) -> dict[str, Any]:
    return sla.report(circuits, outages, goals, month=month, zone=BRT, now=now)


def goal(measure: str, limit: float, months: int = 1, circuits: str = "") -> Goal:
    [one] = sla.goals_of(
        [{"measure": measure, "limit": limit, "months": months, "circuits": circuits}]
    )
    return one


def test_a_month_without_an_outage_is_whole_and_one_with_is_its_share() -> None:
    clean = month_of([circuit()], [], goal("availability", 99.9), goal("mean", 4))
    assert clean["all"] == {"availability": 100.0, "down_s": 0, "outages": 0, "longest_s": 0}
    assert (clean["clean"], clean["rows"]) == (1, [])
    assert clean["goals"][0]["met"] == 1 and clean["goals"][1]["value"] is None

    # 6 h 43 min 12 s of 672 h is one hundredth of the month.
    down = month_of(
        [circuit(1), circuit(2)], [Outage(1, at(3), at(3, 6.72))], goal("availability", 99.5)
    )
    [row] = down["rows"]
    assert (row["availability"], row["down_s"], row["goals"][0]["ok"]) == (99.0, 24192, False)
    assert down["all"]["availability"] == 99.5, "two circuits: half the harm"
    assert (down["goals"][0]["met"], down["goals"][0]["covers"], down["clean"]) == (1, 2, 1)
    assert down["goals"][0]["value"] == 99.5


def test_two_outages_at_once_are_down_once() -> None:
    both = [Outage(1, at(3, 0), at(3, 4)), Outage(1, at(3, 2), at(3, 6))]
    [row] = month_of([circuit()], both)["rows"]
    assert (row["down_s"], row["outages"], row["longest_s"]) == (6 * HOUR, 2, 4 * HOUR)


def test_an_outage_is_shared_between_the_months_it_crossed_and_repaired_in_the_last() -> None:
    over = [Outage(1, at(27, 12), at(2, 0, month=3))]  # 36 h in February, 24 h in March
    mean = goal("mean", 100)
    february = month_of([circuit()], over, mean)["rows"][0]
    march = month_of([circuit()], over, mean, month="2027-03")["rows"][0]
    assert (february["down_s"], march["down_s"]) == (36 * HOUR, 24 * HOUR)
    assert (february["goals"][0]["value"], march["goals"][0]["value"]) == (None, 60.0)


def test_what_does_not_count_is_left_out_whole_or_in_part() -> None:
    maintenance = Outage(1, at(3), at(3, 5), counts=False)
    waited = Outage(1, at(9), at(9, 4), less_s=HOUR)  # an hour at the customer's gate
    [row] = month_of([circuit()], [maintenance, waited], goal("mean", 2))["rows"]
    assert (row["down_s"], row["outages"], row["longest_s"]) == (3 * HOUR, 1, 3 * HOUR)
    assert row["goals"] == [{"value": 3.0, "ok": False}]
    alone = month_of([circuit()], [maintenance])
    assert (alone["rows"], alone["clean"]) == ([], 1)


def test_the_percentile_is_a_time_that_was_had() -> None:
    assert sla.percentile([], 95) is None
    assert sla.percentile([7.0], 95) == 7.0
    assert sla.percentile([float(n) for n in range(1, 21)], 95) == 19.0
    assert sla.percentile([float(n) for n in range(1, 22)], 95) == 20.0
    twenty = [Outage(1, at(1, 24 * d), at(1, 24 * d + d + 1)) for d in range(20)]
    [row] = month_of([circuit()], twenty, goal("p95", 19), goal("mean", 10))["rows"]
    assert [g["value"] for g in row["goals"]] == [19.0, 10.5]
    assert [g["ok"] for g in row["goals"]] == [True, False]


def test_a_goal_looks_back_as_far_as_the_contract_does_at_the_circuits_it_names() -> None:
    """The owner's own example: the time down in six months of one 10G wavelength."""
    wave, other = circuit(1, "sp-rj-10g dwdm 10g"), circuit(2, "sp-mg 1g ethernet")
    outages = [Outage(1, at(5, 0, 1), at(5, 5, 1)), Outage(1, at(5), at(5, 4)),
               Outage(2, at(6), at(6, 30))]  # fmt: skip
    six = goal("down", 8, months=6, circuits="10G DWDM")
    assert datetime.fromtimestamp(sla.window(FEB, BRT, LATER, 6).start, BRT).month == 9
    found = month_of([wave, other], outages, six)
    assert found["goals"][0] | {"value": 9.0, "covers": 1, "met": 0} == found["goals"][0]
    by = {row["id"]: row for row in found["rows"]}
    assert (by[1]["down_s"], by[1]["goals"][0]["ok"]) == (4 * HOUR, False)
    assert by[2]["goals"] == [None], "not one of the circuits it names"

    march = month_of([wave, other], outages, six, month="2027-03")
    [row] = march["rows"]
    assert (row["id"], row["outages"], row["goals"][0]["value"]) == (1, 0, 9.0), "still missed"


def test_an_open_outage_counts_up_to_now_and_the_month_is_so_far() -> None:
    now = at(8)  # a week in
    found = month_of([circuit()], [Outage(1, at(7), None)], goal("mean", 1), now=now)
    [row] = found["rows"]
    assert found["so_far"] and not month_of([circuit()], [])["so_far"]
    assert (row["down_s"], row["availability"]) == (24 * HOUR, 85.714)
    assert row["longest_s"] == 24 * HOUR and row["goals"][0]["value"] is None


def test_a_circuit_is_measured_from_the_day_it_was_ready_to_the_day_it_ceased() -> None:
    half = circuit(1, rfs_date="2027-02-15")  # 14 of the 28 days
    [row] = month_of([half], [Outage(1, at(20), at(20, 3.36))])["rows"]
    assert row["availability"] == 99.0
    [before] = month_of([half], [Outage(1, at(2), at(2, 5))])["rows"]
    assert (before["availability"], before["down_s"]) == (100.0, 0)
    gone = month_of([circuit(1, cease_date="2026-12-31")], [], goal("availability", 99))
    assert gone["all"]["availability"] is None and gone["goals"][0]["value"] is None
    words = month_of([circuit(1, rfs_date="soon")], [Outage(1, at(2), at(2, 6.72))])
    assert words["rows"][0]["availability"] == 99.0, "not a date: in service all along"


def test_a_figure_is_never_rounded_up() -> None:
    [row] = month_of([circuit()], [Outage(1, at(3), at(3) + 1)], goal("availability", 100))["rows"]
    assert row["availability"] == 99.999 and row["goals"][0]["ok"] is False


@pytest.mark.parametrize(
    ("said", "why"),
    [
        ({"measure": "latency", "limit": 1, "months": 1}, "measure"),
        ({"measure": "down", "limit": 1, "months": 2}, "months"),
        ({"measure": "availability", "limit": 101, "months": 1}, "limit"),
        ({"measure": "down", "limit": float("nan"), "months": 1}, "limit"),
        ({"measure": "down", "limit": "x", "months": 1}, "limit"),
        ({"measure": "down", "limit": 1, "months": 1, "circuits": "x" * 121}, "circuits"),
    ],
)
def test_a_goal_that_is_not_one_is_refused(said: dict[str, Any], why: str) -> None:
    with pytest.raises(SlaError, match=why):
        sla.goals_of([said])


def test_ten_goals_and_no_more_a_month_and_a_zone_there_are() -> None:
    with pytest.raises(SlaError, match="at most 10"):
        sla.goals_of([{"measure": "down", "limit": 1, "months": 1}] * 11)
    for month in ("2027-13", "2027", "", "1999-01"):
        with pytest.raises(SlaError, match="month"):
            sla.window(month, BRT, LATER)
    for zone in ("Mars/Olympus", "../../etc/passwd", ""):
        with pytest.raises(SlaError, match="zone"):
            sla.zone_of(zone)


SAID: dict[str, Any] = {
    "began": None,
    "ended": None,
    "counts": True,
    "less_minutes": 0,
    "reason": "",
    "note": "",
}
CLOCK = {"alarm": 1000.0, "case": 1600.0, "restored_at": None}


def settled(clock: dict[str, Any] | None = None, **more: Any) -> dict[str, Any]:
    known = {k: more.pop(k) for k in ("begins", "current") if k in more}
    return outage.settled(SAID | more, zone=BRT, now=at(20), clock=clock, **known)


def test_on_a_case_the_times_are_the_cases_until_a_person_writes_others() -> None:
    assert settled(CLOCK)["began_at"] == 1000.0
    assert settled(CLOCK, begins="case")["began_at"] == 1600.0
    follows = settled(CLOCK | {"restored_at": 2000.0})
    assert (follows["ended_at"], follows["follows"]) == (2000.0, True)
    written = settled(CLOCK, ended="2027-02-03T10:00")
    assert (written["ended_at"], written["follows"]) == (at(3, 10), False)
    assert settled(began="2027-02-03T09:00-05:00")["began_at"] == at(3, 11)


def test_a_time_sent_back_as_it_was_shown_keeps_its_seconds_and_goes_on_following() -> None:
    kept = {"began_at": at(3) + 7.5, "ended_at": at(3, 2) + 9.25, "follows": True}
    shown = {name: outage.written(kept[f"{name}_at"], BRT) for name in ("began", "ended")}
    clock = CLOCK | {"restored_at": kept["ended_at"]}
    again = settled(clock, **shown, current=kept)
    assert {name: again[name] for name in kept} == kept
    corrected = settled(clock, **(shown | {"ended": "2027-02-03T01:30"}), current=kept)
    assert (corrected["ended_at"], corrected["follows"]) == (at(3, 1.5), False)


@pytest.mark.parametrize(
    ("clock", "said", "why"),
    [
        (None, {}, "when did it go down"),
        (None, {"began": "yesterday"}, "not a time"),
        (None, {"began": "2027-02-21T00:00"}, "still to come"),
        (None, {"began": "2027-02-03T10:00", "ended": "2027-02-03T09:00"}, "before it began"),
        (CLOCK | {"restored_at": 2000.0}, {"began": "2027-02-03T10:00"}, "restored before"),
        (CLOCK, {"counts": False}, "say why"),
        (CLOCK, {"less_minutes": 5}, "say why"),
    ],
)
def test_an_outage_that_cannot_be_is_refused(
    clock: dict[str, Any] | None, said: dict[str, Any], why: str
) -> None:
    with pytest.raises(SlaError, match=why):
        settled(clock, **said)


def test_the_vocabularies_are_the_databases_and_the_apis() -> None:
    root = Path(sla.__file__).resolve().parents[2]
    migration = (root / "migrations/0066_service_level.sql").read_text()
    asked = ", ".join(f"'{reason}'" for reason in ("", *outage.REASONS))
    assert f"CHECK (reason IN ({asked}))" in migration
    said = OutageIn.model_json_schema()["properties"]["reason"]["enum"]
    assert said == ["", *outage.REASONS]
    shape = SlaGoalIn.model_json_schema()["properties"]
    assert shape["measure"]["enum"] == list(sla.MEASURES)
    assert shape["months"]["enum"] == list(sla.MONTHS)

"""What a RADIUS file says of a fall, whichever open-source concentrator wrote it (ADR #621)."""

from __future__ import annotations

import time

import pytest

import radiusfile as evening
from netcorenoc.crosscutting.sealing import hiding
from netcorenoc.engine.noc import casefiles, radiuslog, radiusview

WHOLE = {
    "accel-ppp": evening.accel(),
    "detail": evening.detail(),
    "radacct": evening.radacct(),
    "radacct, by tabs": evening.radacct("\t"),
}


@pytest.mark.parametrize("who", WHOLE)
def test_the_same_evening_reads_the_same_from_each(who: str) -> None:
    view = radiusview.of(WHOLE[who])
    assert view is not None
    about, drawn = view.about, view.drawn
    assert (about["online"], about["peak"], about["ended"]) == (11, 13, 5)
    worst = about["worst"]
    assert (worst["lost"], worst["of"], worst["place"]) == (4, 4, "pon2")
    assert (worst["cause"], worst["back"], worst["at"]) == ("Lost-Carrier", 3, evening.CUT)
    assert drawn["places"][0]["place"] == "pon2", "what lost its own together comes first"
    online = {row["place"]: row["online"] for row in drawn["places"]}
    assert online == {"pon1": 4, "pon2": 3, "pon3": 4}
    assert drawn["causes"] == [("Lost-Carrier", 4), ("User-Request", 1)]
    assert sum(drawn["ended"]["line"]) == 4 and sum(drawn["ended"]["asked"]) == 1
    assert len(drawn["at"]) == len(drawn["online"]) <= 96
    assert view.values["lost_place"] == "pon2" and view.values["lost"] == "4"
    assert set(view.values) <= radiusview.FIELDS


def test_of_two_falls_as_large_the_one_nobody_came_back_from_is_told() -> None:
    """The evening of a concentrator that restarts, and then goes for good."""
    names = "acctsessionid,username,nasportid,acctstarttime,acctstoptime,acctterminatecause"
    day, rows = "2026-12-30", [names]
    for user in range(8):
        for start, stop in (("19:00:00", "20:00:00"), ("20:01:00", "21:00:00")):
            who = f"{start}-{user},u{user},pon{user % 2}"
            rows.append(f"{who},{day} {start},{day} {stop},NAS-Error")
    view = radiusview.of("\n".join(rows))
    assert view is not None and view.about["worst"]["back"] == 0
    assert (view.values["lost"], view.values["back"]) == ("8", "0")
    assert "at 21:00:00, 8 sessions ended together, of 8 online" in view.text


def test_the_sign_ins_and_what_nobody_answered() -> None:
    """A request nobody answered fails too: it is not a wrong password."""
    about = casefiles.of("accel-ppp.log", evening.accel().encode()).about["radius"]
    assert (about["refused"], about["unanswered"]) == (1, 1)
    view = radiusview.of(evening.accel())
    assert view is not None and sum(view.drawn["signed"]["accepted"]) == 16
    logins = radiusview.of(evening.logins())
    assert logins is not None and logins.about["online"] is None, "it says nothing of sessions"
    assert logins.drawn["reasons"] == [("pap", 1)] and logins.drawn["online"] is None
    assert sum(logins.drawn["signed"]["accepted"]) == 4


def test_the_system_logs_year_is_the_last_one_that_fits() -> None:
    """VyOS keeps accel-ppp's log in the system log, whose lines have no year."""
    for now in (evening.END + 60, evening.END + 200 * 86400):
        log = radiuslog.read(evening.accel(syslog=True), now=now)
        assert log.first == evening.START and len(log.sessions) == 16
    view = radiusview.of(evening.accel(syslog=True))
    assert view is not None and view.about["worst"]["place"] == "pon2"


def test_a_concentrator_that_goes_silent_ends_what_it_spoke_of() -> None:
    """A power cut at the concentrator writes no stop: its sessions stop being reported."""
    lines, last = [], evening.START + 3600
    for n in range(8):
        for at in range(evening.START, last if n < 2 else evening.CUT, 60):
            kind = "Start" if at == evening.START else "Interim-Update"
            lines += [
                "Thu Jan  1 00:00:00 2026",
                f'\tUser-Name = "user{n}"',
                f'\tNAS-Identifier = "BNG-0{1 if n < 2 else 2}"',
                f'\tAcct-Session-Id = "s{n}"',
                f"\tAcct-Status-Type = {kind}",
                f"\tTimestamp = {at}",
                "",
            ]
    view = radiusview.of("\n".join(lines))
    assert view is not None and view.about["online"] == 2
    worst = view.about["worst"]
    assert (worst["lost"], worst["place"]) == (6, "BNG-02")
    # And one that says it starts again ended all of its own.
    lines += [
        "Thu Jan  1 00:00:00 2026",
        '\tNAS-Identifier = "BNG-01"',
        "\tAcct-Status-Type = Accounting-On",
        f"\tTimestamp = {last}",
        "",
    ]
    again = radiusview.of("\n".join(lines))
    assert again is not None and again.about["online"] == 0
    assert ("NAS-Reboot", 2) in again.drawn["causes"]


@pytest.mark.parametrize(
    "text",
    [
        "",
        "hostname R1\ninterface eth0\n",
        "acctsessionid,acctstarttime\n,\n",
        'Wed Dec 30 21:00:04 2026\n\tUser-Name = "a"\n',
        "[2026-99-99 21:00:04]:  info: ppp0: send [RADIUS(1) Accounting-Request id=1 ]\n",
    ],
)
def test_what_says_nothing_is_only_a_text(text: str) -> None:
    assert radiusview.of(text) is None
    if text:
        assert "radius" not in casefiles.of("x.log", text.encode()).about


def test_the_case_keeps_it_as_radius_and_no_secret() -> None:
    for name, data in (("accel-ppp.log", evening.accel()), ("radius.log", evening.logins())):
        kept = casefiles.of(name, data.encode())
        assert kept.about["label"] == "RADIUS" and evening.SECRET.encode() not in kept.data, name
        assert radiusview.of(kept.data.decode()) is not None, "hiding leaves what is read"
    clean, hidden = hiding.hide(evening.accel())
    assert hidden == 16 and "user10" in clean, "the subscriber is who the case is about"


def test_a_day_of_a_large_concentrator_is_read_in_seconds() -> None:
    """60 000 sessions of 20 000 subscribers: read on a thread, and not for long."""
    head = "radacctid,acctsessionid,username,nasipaddress,nasportid,acctstarttime,acctupdatetime"
    rows = [f"{head},acctstoptime,acctinterval,calledstationid,acctterminatecause"]
    for n in range(60_000):
        began = evening.START + n % 3600
        cells = [n, f"s{n}", f"u{n % 20000}", "10.0.0.1", "", began, began + 60]
        cells += [began + 90 if n % 3 else "", 60, f"pon{n % 64}", "Lost-Carrier"]
        rows.append(",".join(map(str, cells)))
    began_at = time.perf_counter()
    view = radiusview.of("\n".join(rows))
    assert view is not None and view.about["ended"] >= 40_000
    assert len(view.drawn["places"]) == 40 and view.drawn["more"] == 24
    assert time.perf_counter() - began_at < 15, "seconds even on a busy runner"

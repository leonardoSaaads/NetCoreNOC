"""What an operator may say about a situation, by its status, and what each gesture sends."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import domdriver
import uifixtures
from domdriver import dom_test


def _with_history(captured: dict[str, Any], sid: int) -> dict[str, Any]:
    """The captured detail payload with a gesture history on it.

    A fresh corpus replay makes no gestures, so `events` is empty and the history panel is
    unreachable on real data — the same reason `severityBands` doctors the severities it needs.
    The shape is `store/situations/situation_events.py::situation_events`'s five columns and nothing
    else, because a scoped reader is served five and a sixth here would be testing a payload the
    server does not send.
    """
    detail = captured[f"/api/situations/{sid}"]["json"]
    events = [
        {
            "kind": "rename",
            "at": 1_700_000_100.0,
            "actor": "user:2",
            "actor_name": "admin",
            "confidence": None,
        },
        {
            "kind": "operator_split",
            "at": 1_700_000_200.0,
            "actor": "user:2",
            "actor_name": "admin",
            "confidence": 0.8,
        },
    ]
    return {
        **captured,
        f"/api/situations/{sid}": {"status": 200, "json": {**detail, "events": events}},
    }


@dom_test
async def test_the_gesture_history_separates_the_actor_from_the_age_as_text(
    routes: dict[str, Any],
) -> None:
    """**Bug 2's text half, and the half a stylesheet cannot fix.**

    The row renders `" by "`, the actor, then the age. With no separator between the two runs,
    `admin` followed by `2m` is the single string `admin2m` — which is what a maintainer read as
    `admin2` becoming `admin3`, and what a screen reader announces, and what a copy-paste yields.

    Giving the row a flex context repairs where the age is **drawn** and changes none of that: a
    gap is not a character. So the template carries an explicit space, and this is the guard for
    it — `textContent`, deliberately not whitespace-collapsed, because collapsing is precisely the
    operation that erases the difference.

    Appendix B names this blind spot outright: *the DOM harness cannot see whitespace.* It can see
    whether whitespace is **there**, which is a different question and the one that matters here.
    """
    sid, _count = uifixtures.largest_situation(routes["editor"])
    result = domdriver.run_scenario(
        "history", {"routes": _with_history(routes["editor"], sid), "sid": sid}
    )
    assert result["present"], "the history panel did not render for a situation carrying events"
    assert result["lines"], "the history rendered no rows"
    for line, age in zip(result["lines"], result["ages"], strict=True):
        assert age, "a history row rendered no age at all"
        assert not line.endswith(f"admin{age}"), (
            f"the actor and the age are one word: {line!r}. That is Bug 2 — `by admin` + `2m` "
            f"reads as `admin2m`, and a minute later as `admin3m`."
        )
        # Derived rather than asserted against a literal: whatever precedes the age must end in
        # whitespace, so the two runs are separate words however the row is composed.
        before = line[: line.rindex(age)]
        assert before != before.rstrip(), (
            f"nothing separates {before!r} from the age {age!r} in {line!r}"
        )


@dom_test
async def test_a_permalink_followed_from_inside_situations_opens_the_card_it_names(
    routes: dict[str, Any],
) -> None:
    """**F108.** The permalink is the sharing mechanism — `card.js` calls it *"a link to this
    situation alone, shareable during the incident"* — and the case that failed is the one that
    happens during an incident: an operator already on Situations pastes a colleague's link.

    A hash change inside one view does not remount the component, so `componentDidMount`'s deep
    link was read once and never again. Measured in a browser: the address bar read
    `#/situations/41` while the card for 38 was the one still open, with no error and no empty
    state to say so.

    Driven here as three steps, and the **first two are the control**: a first permalink from
    outside the screen, then a second from inside it. If only the second worked the guard would be
    asserting a coincidence; if only the first worked, that is the defect.
    """
    listing = routes["editor"]["/api/situations?limit=50"]["json"]
    assert len(listing) >= 2, "the corpus must offer two situations for a permalink to move between"
    first, second = listing[0]["id"], listing[1]["id"]

    result = domdriver.run_scenario(
        "permalink",
        {
            "routes": routes["editor"],
            "fragments": [f"#/situations/{first}", f"#/situations/{second}", "#/overview"],
        },
    )
    steps = result["steps"]
    assert steps[0]["expanded"] == [str(first)], (
        f"a permalink reached from outside the screen did not open #{first}: {steps[0]}"
    )
    assert str(second) in steps[1]["expanded"], (
        f"the address moved to {steps[1]['hash']} and the card for #{second} did not open — the "
        f"cards expanded are {steps[1]['expanded']}. That is F108."
    )
    assert steps[2]["expanded"] == [], "leaving the screen did not take the cards with it"


def _in_state(
    captured: dict[str, Any], sid: int, *, status: str, events: list[Any]
) -> dict[str, Any]:
    """The captured detail payload put into one of the four states DECISIONS #291 names.

    A corpus replay makes no gestures and closes nothing, so three of the four are unreachable on
    real data — the same reason `severityBands` doctors severities and `_with_history` doctors
    events. Only the two fields the decision turns on are moved; everything else is the server's.
    """
    detail = captured[f"/api/situations/{sid}"]["json"]
    listing = [
        {**row, "status": status} if row["id"] == sid else row
        for row in captured["/api/situations?limit=50"]["json"]
    ]
    return {
        **captured,
        "/api/situations?limit=50": {"status": 200, "json": listing},
        f"/api/situations/{sid}": {
            "status": 200,
            "json": {**detail, "status": status, "events": events},
        },
    }


JUDGEMENT = [
    {
        "kind": "verdict",
        "at": 1_700_000_300.0,
        "actor": "user:2",
        "actor_name": "admin",
        "confidence": None,
    }
]


NOT_A_JUDGEMENT = [
    # Every one of these PROMOTES a situation to `open` and none of them says anything about
    # whether the alarms belong together. If the card keyed on the status it would treat this as
    # judged, which is the reading DECISIONS #291 rejects.
    {
        "kind": "rename",
        "at": 1_700_000_100.0,
        "actor": "user:2",
        "actor_name": "admin",
        "confidence": None,
    },
    {
        "kind": "manual_clear",
        "at": 1_700_000_200.0,
        "actor": "user:2",
        "actor_name": "admin",
        "confidence": None,
    },
]


def test_the_console_and_the_store_agree_on_which_gestures_assert() -> None:
    """**The mirror, checked** (DECISIONS #291).

    `format.js::ASSERTING_KINDS` decides whether a card treats a situation as judged, and the
    literal it mirrors lives in `store/situations/situation_events.py`, where the prohibition is
    enforced. Two copies of a set is how one of them comes to be wrong; this reads both files, so
    the day they diverge is the day this fails rather than the day an operator is offered a gesture
    the appliance no longer counts.
    """
    import netcorenoc
    from netcorenoc.store.situations.situation_events import ASSERTING_KINDS

    ui = Path(netcorenoc.__file__).resolve().parent / "ui"
    source = (ui / "app" / "core" / "format.js").read_text(encoding="utf-8")
    match = re.search(r"ASSERTING_KINDS = new Set\(\[([^\]]*)\]\)", source, re.S)
    assert match, "format.js no longer mirrors ASSERTING_KINDS in a form this can read"
    mirrored = set(re.findall(r'"([a-z_]+)"', match.group(1)))
    assert mirrored == set(ASSERTING_KINDS), (
        f"the console counts {sorted(mirrored)} as asserting and the store counts "
        f"{sorted(ASSERTING_KINDS)}. One of them is wrong about what a gesture means."
    )


@dom_test
async def test_every_status_offers_exactly_its_own_gestures(routes: dict[str, Any]) -> None:
    """ADR #491: what the bar offers is the situation's status, nothing else.

    * `new` — Confirm grouping, the merge and the move, the marks and the name;
    * `open` — Start working this and the merge, **no Confirm** whatever the history says (it is
      confirmed; the "judged" fold that kept offering it after a merge is gone), no Close;
    * `pending` — no Confirm and no restructure: Accept or Reject answer a proposal, and a Confirm
      there used to open a second Open situation beside the one the alarms belonged to;
    * `resolved` — nothing: no Confirm, no Close, and none of the restructures the server refuses.
    """
    sid, _count = uifixtures.largest_situation(routes["editor"])
    editor = routes["editor"]

    def state(status: str, events: list[dict[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = domdriver.run_scenario(
            "actionSurface",
            {"routes": _in_state(editor, sid, status=status, events=events), "sid": sid},
        )["before"]
        return out

    fresh = state("new", [])
    assert "Confirm grouping" in fresh["grouping"], fresh["grouping"]
    assert "Merge…" in fresh["grouping"], fresh["grouping"]
    assert not fresh["promote"], "a new situation offers Start working this (ADR #480)"
    assert fresh["restructure"] and fresh["nameField"] and fresh["selectAll"]
    assert fresh["marks"] > 0 and fresh["declares"] >= 3 * fresh["marks"]

    for events in (
        [],
        NOT_A_JUDGEMENT,
        JUDGEMENT,
        [{**JUDGEMENT[0], "kind": "merge", "confidence": 0.8}],
    ):
        opened = state("open", events)
        assert not any("Confirm" in b for b in opened["grouping"]), (events, opened["grouping"])
        assert not any("Close" in b for b in opened["grouping"]), opened["grouping"]
        assert opened["judged"] is None and opened["adjust"] is False
        assert opened["promote"], "an open situation without a case offers no Start working this"
        assert opened["restructure"] is True
        assert opened["marks"] == fresh["marks"] and opened["declares"] == fresh["declares"]

    pending = state("pending", [])
    assert pending["grouping"] == [], pending["grouping"]
    assert pending["restructure"] is False and not pending["promote"]

    resolved = state("resolved", JUDGEMENT)
    assert resolved["grouping"] == [], resolved["grouping"]
    assert resolved["restructure"] is False, (
        "the restructure block is offered on a resolved situation; the server answers 409 to all "
        "three of its gestures, so the console would be offering what will be refused"
    )
    assert resolved["nameField"], "a resolved situation can still be named"


def _two_live(captured: dict[str, Any], sid: int) -> tuple[dict[str, Any], int]:
    """The captured payloads with a second live situation to move into, and its id.

    The listing is what the destination picker offers; a corpus replay leaves most situations
    `resolved` by the correlator's own merges, so one other row is made live here.
    """
    listing = captured["/api/situations?limit=50"]["json"]
    other = next(int(row["id"]) for row in listing if int(row["id"]) != sid)
    # ADR #489: a situation with no member left is nothing to merge with, so the picker skips it —
    # the one made live here keeps at least one alarm, as a live situation does.
    live = [
        {**row, "status": "new", "alarm_count": max(int(row.get("alarm_count") or 0), 1)}
        if int(row["id"]) in (sid, other)
        else row
        for row in listing
    ]
    routed = {
        **captured,
        "/api/situations?limit=50": {"status": 200, "json": live},
        f"POST /api/situations/{sid}/move": {
            "status": 200,
            "json": {"status": "moved", "moved": 2},
        },
        f"POST /api/situations/{other}/merge": {"status": 200, "json": {"status": "merged"}},
    }
    return routed, other


@dom_test
async def test_moving_several_members_is_one_request_and_moving_all_is_a_merge(
    routes: dict[str, Any],
) -> None:
    """v0.29.0 (ADR #436): the gesture the operator made, as one request.

    Two members ticked are **one** `/move` carrying both ids — not one request per alarm, each of
    which asserted its alarm apart from the others travelling with it. Every member ticked is a
    **merge** of this situation into the destination (the server refuses a move that would empty
    its source, which is what left "(no members)" ghosts), and the card then opens the destination.
    """
    sid, count = uifixtures.largest_situation(routes["editor"])
    assert count >= 3, "the largest captured situation is too small to tick two and keep one"
    routed, other = _two_live(routes["editor"], sid)
    members = uifixtures.member_ids(routes["editor"], sid)

    some = domdriver.run_scenario("restructure", {"routes": routed, "sid": sid, "count": 2})
    assert some["label"] == "Move 2 selected…", some["label"]
    assert some["waits"], "the window's button works before a situation is picked"
    assert some["result"]["act"] == f"Move to #{other}", some["result"]
    assert "2 alarms" in some["result"]["said"] and f"#{other}" in some["result"]["said"]
    assert any("A new situation" in row for row in some["offered"]), some["offered"]
    assert [r["path"] for r in some["sent"]] == [f"/api/situations/{sid}/move"], some["sent"]
    body = some["sent"][0]["body"]
    assert body["alarm_ids"] == members[:2] and body["to_situation_id"] == other, body
    assert "alarm_id" not in body, "a move of two alarms named one alarm"

    every = domdriver.run_scenario("restructure", {"routes": routed, "sid": sid, "count": "all"})
    assert every["label"] == "Merge…", every["label"]
    assert every["result"]["act"] == f"Merge into #{other}", every["result"]
    assert not any("A new situation" in row for row in every["offered"]), every["offered"]
    assert every["sent"] == [
        {
            "path": f"/api/situations/{other}/merge",
            "body": {"from_situation_id": sid, "confidence": 0.8},
        }
    ], every["sent"]
    assert every["hash"] == f"#/situations/{other}", "the card did not open the destination"


@dom_test
async def test_a_restructured_new_situation_still_offers_confirm(routes: dict[str, Any]) -> None:
    """ADR #436, #489: a move or a merge changes a New grouping; it does not say it is right.

    The next thing an operator does after moving the wrong alarms out is confirm what is left, so a
    New situation keeps Confirm after any restructure — and stays New until it is pressed.
    """
    sid, _count = uifixtures.largest_situation(routes["editor"])
    for kind in ("move", "merge", "operator_split"):
        event = {**JUDGEMENT[0], "kind": kind, "confidence": 0.8}
        state = domdriver.run_scenario(
            "actionSurface",
            {"routes": _in_state(routes["editor"], sid, status="new", events=[event]), "sid": sid},
        )["before"]
        assert "Confirm grouping" in state["grouping"], (kind, state["grouping"])
        assert state["restructure"] is True, kind


@dom_test
async def test_repeated_gestures_are_one_counted_history_row(routes: dict[str, Any]) -> None:
    """v0.29.0 (ADR #436): twenty hand-clears are one row reading `manual clear` and a count.

    The maintainer's card listed twenty identical `move` rows and twenty `manual clear` rows. Each
    event is still recorded; the console counts a run of the same kind, actor and confidence
    instead of repeating it, and a multi-alarm move counts its alarms.
    """
    sid, _count = uifixtures.largest_situation(routes["editor"])
    base = {"actor": "user:2", "actor_name": "admin"}
    events = [
        {**base, "kind": "move", "at": 1_700_000_000.0, "confidence": 0.8, "moved": 20},
        *(
            {**base, "kind": "manual_clear", "at": 1_700_000_100.0 + i, "confidence": None}
            for i in range(20)
        ),
        {**base, "kind": "verdict", "at": 1_700_000_900.0, "confidence": 1.0},
    ]
    detail = routes["editor"][f"/api/situations/{sid}"]["json"]
    routed = {
        **routes["editor"],
        f"/api/situations/{sid}": {"status": 200, "json": {**detail, "events": events}},
    }
    result = domdriver.run_scenario("history", {"routes": routed, "sid": sid})
    lines = [" ".join(line.split()) for line in result["lines"]]
    assert len(lines) == 3, lines
    assert lines[0].startswith("move · 20 alarms"), lines[0]
    times = "\u00d7"  # the multiplication sign the row prints before a count
    assert lines[1].startswith(f"manual clear {times}20"), lines[1]
    assert lines[2].startswith("verdict") and times not in lines[2], lines[2]


@dom_test
async def test_the_mark_column_header_marks_and_clears_every_row(routes: dict[str, Any]) -> None:
    """**"A way to clear every row at once"**, and it is invariant 2's contract through a new door.

    Measured: one corpus situation holds **1 051** members. Ticking them one at a time is not a
    gesture anybody completes, so the mark column's header ticks and clears the lot — and the
    thing that must stay true is that the ids the split then sends are **exactly** the membership
    and nothing else, which is what
    `test_a_partial_split_sends_exactly_the_marked_ids_and_no_others` protects for the manual path.
    """
    sid, count = uifixtures.largest_situation(routes["editor"])
    members = uifixtures.member_ids(routes["editor"], sid)
    result = domdriver.run_scenario("markAll", {"routes": routes["editor"], "sid": sid})
    assert result["ticked"] == count, f"{result['ticked']} of {count} rows were marked"
    # ADR #489: every member ticked is the whole situation, so what is offered is its merge.
    assert result["offered"] == "Merge…", result["offered"]
    assert not any(b.startswith("Move") for b in result["afterOffered"]), result["afterOffered"]
    assert len(members) == count
    assert result["drawn"] == [count], "a short membership is drawn whole"


@dom_test
async def test_a_storms_situation_draws_some_rows_and_marks_them_all(
    routes: dict[str, Any],
) -> None:
    """ADR #588: one storm's situation held 1 458 alarms, and its card drew a row for each — a page
    56 000 px tall. Fifty are drawn and the rest are asked for; the header still marks every member,
    drawn or not, so what it offers is the merge of the whole."""
    sid, _count = uifixtures.largest_situation(routes["editor"])
    detail = routes["editor"][f"/api/situations/{sid}"]["json"]
    many = [{**detail["alarms"][0], "id": 9_000 + n} for n in range(320)]
    routed = {
        **routes["editor"],
        f"/api/situations/{sid}": {"status": 200, "json": {**detail, "alarms": many}},
    }
    result = domdriver.run_scenario("markAll", {"routes": routed, "sid": sid})
    assert result["ticked"] == 50 and result["afterUntick"] == 0
    assert result["offered"] == "Merge…", "marking the header marked only the rows drawn"
    assert result["drawn"] == [50, 150, 320]
    # CONTROL: the same control the other way. A select-all that cannot be undone leaves an
    # operator who mis-clicked with 1 051 checkboxes to untick.
    assert result["afterUntick"] == 0, f"{result['afterUntick']} rows are still marked after untick"

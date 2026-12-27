"""A case's tickets on its screen (ADR #584): the ticket and how it is, the two ways of giving the
case one, and why when it could not be."""

from __future__ import annotations

from typing import Any

from test_noc_dom import _case_routes

from netcorenoc.store import Store

import domdriver
from domdriver import dom_test

LINK = "The issue's key, as in NOC-12"


def _desk(**over: Any) -> dict[str, Any]:
    return {
        "use": "jira",
        "name": "Jira",
        "plugin": "jira",
        "ticket": None,
        "opens": True,
        "links": LINK,
        "asked": None,
    } | over


TICKET = {
    "name": "NOC-12",
    "url": "https://acme.atlassian.net/browse/NOC-12",
    "status": "In Progress",
    "state": "open",
    "linked_at": 1.0,
    "seen_at": 2.0,
}
WITH = _desk(ticket=TICKET, opens=False)


Case = tuple[dict[str, dict[str, Any]], int]


def _run(case: Case, desks: list[dict[str, Any]], *steps: list[Any]) -> dict[str, Any]:
    """The case's page, open for somebody who works it, with these desks."""
    tables, sid = case
    mine = dict(tables["editor"])
    mine[f"/api/noc/cases/{sid}"]["json"]["desks"] = desks
    mine[f"POST /api/noc/cases/{sid}/tickets"] = {"desks": [WITH]}
    params = {"routes": mine, "at": f"#/cases/{sid}", "steps": list(steps)}
    return domdriver.run_scenario("plugins", params)


@dom_test
async def test_a_case_shows_its_ticket_and_how_it_is(store: Store) -> None:
    case = await _case_routes(store)
    gone = _desk(use="now", name="ServiceNow", ticket=TICKET | {"state": "missing"}, opens=False)
    shown = _run(case, [WITH, gone], ["see", "case"])
    screen = shown["case"]["screen"]
    assert "NOC-12" in screen and "In Progress" in screen
    assert "Not found there" in screen
    assert "Open a ticket" not in shown["case"]["buttons"]
    assert _run(case, [], ["see", "case"])["case"]["screen"].count("Tickets") == 0


@dom_test
async def test_a_ticket_is_opened_or_linked_from_the_case(store: Store) -> None:
    case = await _case_routes(store)
    opened = _run(case, [_desk()], ["press", "Open a ticket"], ["see", "after"])
    path = f"/api/noc/cases/{case[1]}/tickets"
    assert opened["posts"][-1] == {"path": path, "body": {"use": "jira"}}
    assert "NOC-12" in opened["after"]["screen"], "from the answer, without waiting"
    linked = _run(
        case,
        [_desk()],
        ["press", "Link existing"],
        ["type", LINK, " NOC-12 "],
        ["submit", ".tk-link"],
    )
    assert linked["posts"][-1]["body"] == {"use": "jira", "ticket": "NOC-12"}


@dom_test
async def test_one_on_its_way_offers_nothing_and_one_refused_says_why(store: Store) -> None:
    case = await _case_routes(store)
    waits = _desk(asked={"status": "waiting", "detail": ""})
    shown = _run(case, [waits], ["see", "case"])
    assert "Opening…" in shown["case"]["screen"]
    assert "Open a ticket" not in shown["case"]["buttons"]
    failed = _desk(asked={"status": "failed", "detail": "Field 'labels' cannot be set"})
    shown = _run(case, [failed], ["see", "case"])
    assert "Field 'labels' cannot be set." in shown["case"]["screen"]
    assert "Open a ticket" in shown["case"]["buttons"]

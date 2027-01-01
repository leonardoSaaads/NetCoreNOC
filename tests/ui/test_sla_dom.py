"""A customer's service level on its screens (ADR #587): off until turned on, a month as the server
worked it out, an outage corrected where it stands, the CSV with every circuit, and a case's own
circuits."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from test_noc_customers_dom import _tables
from test_noc_dom import _case_routes

from netcorenoc.api import create_app
from netcorenoc.main import Engine
from netcorenoc.store import Store

import authutil
import domdriver
from domdriver import dom_test

GOALS = [
    {"measure": "availability", "limit": 99.9, "months": 1, "circuits": ""},
    {"measure": "down", "limit": 8, "months": 6, "circuits": "10g dwdm"},
]
ON = {"enabled": True, "goals": GOALS, "zone": "America/Sao_Paulo", "begins": "alarm"}
Kept = tuple[dict[str, Any], str, int]


def _run(routes: dict[str, Any], at: str, *steps: list[Any]) -> dict[str, Any]:
    params = {"routes": routes, "at": at, "steps": list(steps)}
    return domdriver.run_scenario("plugins", params)


@pytest.fixture
async def kept(store: Store) -> Kept:
    """What an editor reads: a customer with its circuits, one of them down in February 2026."""
    tables, customer, circuit = await _tables(store)
    routes, base = tables["editor"], f"/api/noc/customers/{customer}"
    app = create_app(Engine(store, asyncio.Queue()), rate_capacity=1000.0)
    editor = await authutil.client_as(app, "editor")
    try:
        routes[f"{base}/sla?"] = {"status": 200, "json": (await editor.get(f"{base}/sla")).json()}
        assert (await editor.post(f"{base}/sla", json=ON)).status_code == 200
        down = {"began": "2026-02-03T10:00", "ended": "2026-02-03T14:30", "note": "=cmd()"}
        made = await editor.post(f"{base}/outages", json={"circuit_id": circuit, **down})
        assert made.status_code == 200, made.text
        for asked in ("?month=2026-02", "?month=2026-02&every=true"):
            answer = await editor.get(f"{base}/sla{asked}")
            routes[f"{base}/sla{asked}"] = {"status": 200, "json": answer.json()}
    finally:
        await editor.aclose()
    return routes, base, customer


@dom_test
async def test_it_is_off_until_somebody_says_what_the_contract_asks(kept: Kept) -> None:
    routes, base, customer = kept
    routes[f"POST {base}/sla"] = routes[f"{base}/sla?month=2026-02"]["json"]
    at = f"#/customers/{customer}/circuits"
    assert "Service level" in _run(routes, at, ["see", "list"])["list"]["screen"]
    shown = _run(
        routes,
        f"{at}/sla",
        ["see", "off"],
        ["press", "Turn on"],
        ["press", "Add a goal"],
        ["type", "At least, %", "99.9"],
        ["press", "Add a goal"],
        ["press", "Remove goal 1"],
        ["choose", "Measure", "p95"],
        ["type", "At most, hours", "4"],
        ["choose", "Over", "6"],
        ["type", "Circuits with", "10g dwdm"],
        ["submit", ".sla-form"],
        ["see", "on"],
    )
    assert "Turn on" in shown["off"]["buttons"] and "Print" not in shown["off"]["buttons"]
    [asked] = [p["body"] for p in shown["posts"] if p["path"] == f"{base}/sla"]
    assert asked["enabled"] is True and asked["begins"] == "alarm" and asked["version"] == 0
    assert asked["goals"] == [
        {"measure": "p95", "limit": 4, "months": 6, "circuits": "10g dwdm"},
    ]
    assert "Service level · February 2026" in shown["on"]["screen"]


@dom_test
async def test_the_month_says_what_was_met_what_was_down_and_what_it_cannot_know(
    kept: Kept,
) -> None:
    routes, base, customer = kept
    routes[f"{base}/sla?"] = routes[f"{base}/sla?month=2026-02"]
    at = f"#/customers/{customer}/circuits/sla"
    shown = _run(routes, at, ["see", "month"], ["press", "CSV"], ["see", "after"])
    screen = shown["month"]["screen"]
    for words in (
        "99.33%",  # 4 h 30 min of February's 672 hours, on the circuit
        "4h 30m",
        "Availability ≥ 99.9% over the month · every circuit",
        "No circuit has those words.",
        "2026-02-03 10:00",
        "America/Sao_Paulo time",
        "a trap that never arrived is not here",
        "Turned on after this month began",
    ):
        assert words in screen, words
    [file] = shown["files"]
    circuits = routes[f"{base}/sla?month=2026-02"]["json"]["report"]["circuits"]
    assert file.startswith("\ufeff") and len(file.splitlines()) == circuits + 1, "every circuit"
    assert '"missed 99.33"' in file


@dom_test
async def test_an_outage_is_corrected_where_it_stands(kept: Kept) -> None:
    routes, base, customer = kept
    routes[f"{base}/sla?"] = routes[f"{base}/sla?month=2026-02"]
    [outage] = routes[f"{base}/sla?month=2026-02"]["json"]["outages"]
    routes[f"POST {base}/outages/{outage['id']}"] = outage
    routes[f"POST {base}/outages/{outage['id']}/delete"] = {"id": outage["id"], "deleted": True}
    at = f"#/customers/{customer}/circuits/sla"
    done = _run(
        routes,
        at,
        ["press", "Change"],
        ["choose", "Counts", "some"],
        ["type", "Minutes that do not", "45"],
        ["choose", "Why", "customer"],
        ["submit", ".sla-outage"],
        ["press", "Change"],
        ["press", "Remove"],
        ["see", "sure"],
        ["press", "Remove"],
    )
    changed, removed = done["posts"]
    assert changed["body"] == {
        "began": "2026-02-03T10:00",
        "ended": "2026-02-03T14:30",
        "note": "=cmd()",
        "counts": True,
        "less_minutes": 45,
        "reason": "customer",
        "version": outage["version"],
    }
    assert "Recorded by mistake?" in done["sure"]["screen"], "asked first"
    assert removed["path"] == f"{base}/outages/{outage['id']}/delete"


@dom_test
async def test_a_case_says_which_circuits_it_put_down(store: Store) -> None:
    tables, sid = await _case_routes(store)
    routes = tables["editor"]
    case = routes[f"/api/noc/cases/{sid}"]["json"]
    at = f"#/cases/{sid}"
    assert case["sla"] is None
    assert "Circuits down" not in _run(routes, at, ["see", "off"])["off"]["screen"]
    outage = {
        "id": 5,
        "customer_id": 7,
        "circuit_id": 3,
        "designation": "SP-RJ-10G",
        "case": sid,
        "began_at": 1_770_000_000.0,
        "ended_at": 1_770_009_000.0,
        "began": "2026-02-01T23:40",
        "ended": "2026-02-02T02:10",
        "zone": "America/Sao_Paulo",
        "follows": True,
        "counts": True,
        "less_minutes": 0,
        "reason": "",
        "note": "",
        "version": 1,
    }
    case["sla"] = {"customers": [{"id": 7, "name": "Acme"}], "outages": [], "reasons": {}}
    found = {"circuits": [{"id": 3, "designation": "SP-RJ-10G", "a_end": "SP", "z_end": "RJ"}]}
    routes["/api/noc/customers/7/circuits?q=10g&limit=6"] = {
        "status": 200,
        "json": found | {"total": 1},
    }
    routes["POST /api/noc/customers/7/outages"] = outage
    done = _run(
        routes,
        at,
        ["press", "Add a circuit"],
        ["type", "Which circuit?", "10g"],
        ["press", "SP-RJ-10G"],
        ["see", "added"],
    )
    assert done["posts"][-1]["body"] == {"circuit_id": 3, "situation_id": sid}
    assert "SP-RJ-10G" in done["added"]["screen"] and "2h 30m" in done["added"]["screen"]
    # The console's clock, as everywhere on the case; the customer's, named, where it is changed.
    assert "2026-02-02 02:40:00 Z" in done["added"]["screen"]
    routes[f"/api/noc/cases/{sid}"]["json"]["sla"]["outages"] = [outage]
    done = _run(routes, at, ["press", "Change the outage of SP-RJ-10G"], ["see", "form"])
    assert "Went down · America/Sao_Paulo" in done["form"]["screen"]
    routes[f"/api/noc/cases/{sid}"]["json"]["sla"]["outages"] = []
    # What the faults reach is one press, and only of the customers whose service level is on.
    reached = [
        {"id": n, "customer_id": customer, "designation": name, "state": state, "why": "x"}
        for n, customer, name, state in (
            (3, 7, "SP-RJ-10G", "affected"),
            (4, 7, "SP-BH-10G", "at_risk"),
            (9, 8, "GLX-1", "affected"),
        )
    ]
    said = {"over": False, "known": 3, "unplaced": 0, "affected": 2, "at_risk": 1}
    routes[f"/api/noc/cases/{sid}/impact"] = said | {"customers": [], "circuits": reached}
    done = _run(routes, at, ["press", "Add the affected one"], ["see", "added"])
    assert [p["body"] for p in done["posts"]] == [{"circuit_id": 3, "situation_id": sid}]
    assert "2h 30m" in done["added"]["screen"], "and there is nothing left to press"
    assert "Add the" not in done["added"]["screen"] and "Add a circuit" in done["added"]["screen"]

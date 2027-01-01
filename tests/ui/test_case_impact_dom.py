"""What a cut reaches, on the case's screen (ADR #609): the figure, its share of the book, and each
circuit with whose it is and why it is there."""

from __future__ import annotations

from typing import Any

from test_noc_dom import _case_routes

from netcorenoc.store import Store

import domdriver
from domdriver import dom_test


def _circuit(n: int, **over: Any) -> dict[str, Any]:
    return {
        "id": n,
        "customer_id": 1,
        "customer": "Acme",
        "designation": f"SPO-RJO-{n:03}",
        "a_end": "São Paulo",
        "z_end": "Rio",
        "bandwidth": "10G",
        "service": "MPLS",
        "owner": "",
        "state": "affected",
        "why": "xe-0/0/1 on core-a is in alarm",
    } | over


def _said(circuits: list[dict[str, Any]], known: int, **over: Any) -> dict[str, Any]:
    affected = [c for c in circuits if c["state"] == "affected"]
    return {
        "over": False,
        "known": known,
        "unplaced": 0,
        "affected": len(affected),
        "at_risk": len(circuits) - len(affected),
        "customers": [{"name": n, "circuits": 1} for n in {c["owner"] or "Acme" for c in affected}],
        "circuits": circuits,
    } | over


Case = tuple[dict[str, dict[str, Any]], int]


def _screen(case: Case, impact: dict[str, Any], *steps: list[Any]) -> str:
    tables, sid = case
    routes = {**tables["editor"], f"/api/noc/cases/{sid}/impact": impact}
    params = {"routes": routes, "at": f"#/cases/{sid}", "steps": [*steps, ["see", "case"]]}
    shown = domdriver.run_scenario("plugins", params)
    return " ".join(str(shown["case"]["screen"]).split())


@dom_test
async def test_a_cut_says_how_many_circuits_and_whose(store: Store) -> None:
    longer = "core-a and agg-b are joined by a longer way"
    circuits = [
        *(_circuit(n, owner=f"Customer {n}") for n in range(1, 6)),
        _circuit(9, state="at_risk", why=longer),
    ]
    case = await _case_routes(store)
    screen = _screen(case, _said(circuits, 40))
    assert "5 circuits affected · 5 customers" in screen
    assert "1 at risk · 40 checked" in screen
    assert "SPO-RJO-001" in screen and "Affected" in screen and "Customer 1 · 10G" in screen
    assert "xe-0/0/1 on core-a is in alarm" in screen
    assert "SPO-RJO-009" not in screen and "Show all 6" in screen
    whole = _screen(case, _said(circuits, 40), ["press", "Show all 6"])
    assert "SPO-RJO-009" in whole and "At risk" in whole and longer in whole


@dom_test
async def test_nothing_is_said_where_nothing_is_known(store: Store) -> None:
    case = await _case_routes(store)
    assert "Impact" not in _screen(case, _said([], 0))
    none = _screen(case, _said([], 12, unplaced=5))
    assert "None of the 7 circuits on this network passes there." in none
    assert "5 more could not be checked." in none
    assert "No circuit's path names a device here." in _screen(case, _said([], 5, unplaced=5))
    over = _screen(case, _said([_circuit(1)], 3, over=True))
    assert "1 circuit was affected" in over
    assert "Restored" in over and "Affected" not in over, "it is back, and the case says so"

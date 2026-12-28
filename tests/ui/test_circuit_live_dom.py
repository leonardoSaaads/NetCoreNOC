"""How a circuit is now, as its customer's screens draw it (ADR #614): how many are affected, one in
one word and the fact behind it, and what passed the port that is down. What is not read says so."""

from __future__ import annotations

import time
from typing import Any

from test_broker_access_dom import NOC, _customer

import domdriver
from domdriver import dom_test

CKT = f"{NOC}/circuits"
LIST = f"{CKT}?q=&status=&limit=100&offset=0"
AFFECTED = f"{CKT}?q=&status=&state=affected&limit=100&offset=0"
STATES = {"affected": 1, "at_risk": 0, "unknown": 0, "quiet": 1, "up": 3}


def _port(pid: int | None, name: str, **now: Any) -> dict[str, Any]:
    nothing = dict.fromkeys(
        ("alias", "state", "since", "read_at", "said", "speed_bps", "in_bps", "out_bps")
    )
    more = dict.fromkeys(("errors_s", "rx_dbm", "tx_dbm"))
    return {"id": pid, "port": name, "name": name, **nothing, **more, **now}


def _circuit(state: str = "affected", why: str = "xe-0/0/1 on core-a is down") -> dict[str, Any]:
    hop = {"site": "SILA", "segment": "Client Port", "fields": {"Device": "core-a", "Port": "1"}}
    return {
        **{"id": 5, "designation": "CID-1 QATAR", "status": "", "service": "ETH", "provider": ""},
        **{
            "bandwidth": "10G",
            "a_end": "SILA",
            "z_end": "DOHA",
            "path": [hop, hop | {"site": "D"}],
        },
        **{
            "attributes": {},
            "notes": "",
            "version": 1,
            "source": "person",
            "hops": 2,
            "customer_id": 1,
        },
        **{"state": state, "why": why, "since": time.time() - 120},
    }


def _routes(**circuit: Any) -> dict[str, Any]:
    one = _circuit(**circuit)
    down = _port(3, "xe-0/0/1", state="down", since=time.time() - 120, errors_s=0.0, rx_dbm=-40.0)
    up = _port(4, "xe-0/0/2", state="up", in_bps=2.5e9, out_bps=1e9, errors_s=0.0, rx_dbm=-3.1)
    unread = _port(None, "xe-0/0/9", said="no such port on this device")
    hops = [
        {
            "site": "SILA",
            "segment": "Client Port",
            "ne_id": 1,
            "element": "core-a",
            "ports": [down],
        },
        {
            "site": "D",
            "segment": "Client Port",
            "ne_id": 2,
            "element": "pe-1",
            "ports": [up, unread],
        },
    ]
    listed = {"circuits": [one], "total": 5, "statuses": [], "states": STATES}
    past = {
        **{"at": [1.0, 61.0, 121.0], "in_bps": [1e9, 2e9, None], "out_bps": [1e9, 1e9, None]},
        **{"errors_s": [0.0, 4.0, None], "rx_dbm": [-3.0, -9.0, -40.0], "tx_dbm": [None] * 3},
    }
    live = {"state": one["state"], "why": one["why"], "since": one["since"], "hops": hops}
    routes = _customer()
    routes[NOC] = routes[NOC] | {"circuits": 5}
    return routes | {
        "/api/noc/circuits/state": {"customers": {"1": STATES}},
        LIST: listed,
        AFFECTED: listed | {"total": 1},
        f"{CKT}/5": {"status": 200, "json": one},
        f"{CKT}/5/live": {"status": 200, "json": live},
        **{f"{CKT}/5/ports/{pid}?hours={h}": past for pid in (3, 4) for h in (6, 24, 168)},
    }


def _run(at: str, *steps: list[Any], **circuit: Any) -> dict[str, Any]:
    return domdriver.run_scenario(
        "plugins", {"routes": _routes(**circuit), "at": at, "steps": list(steps)}
    )


@dom_test
def test_the_list_says_how_each_is_and_keeps_the_affected_alone() -> None:
    ran = _run("#/customers/1/circuits", ["see", "all"], ["press", "1 affected"])
    screen = ran["all"]["screen"]
    assert "1 circuit affected" in screen, "the customer's head says it on every part of its book"
    assert "5 all1 affected1 no alarms3 up" in screen.replace(" 1 ", "1 ").replace(" 3 ", "3 ")
    assert "Affected" in screen and "xe-0/0/1 on core-a is down" in screen
    assert AFFECTED in ran["reads"]


@dom_test
def test_a_circuit_opens_on_the_port_that_is_down_and_draws_what_passed() -> None:
    ran = _run(
        "#/customers/1/circuits/5",
        ["see", "down"],
        ["press", "xe-0/0/2"],
        ["press", "7 days"],
        ["see", "other"],
    )
    screen = ran["down"]["screen"]
    assert "xe-0/0/1 on core-a is down" in screen and "no such port on this device" in screen
    assert "3.1 dBm" in screen
    assert f"{CKT}/5/ports/3?hours=24" in ran["reads"], "the one that is down is drawn first"
    assert f"{CKT}/5/ports/4?hours=168" in ran["reads"]
    for chart in ("Traffic", "Errors", "Optical power"):
        assert chart in ran["other"]["screen"], chart


@dom_test
def test_a_circuit_nobody_measures_does_not_say_that_it_is_up() -> None:
    ran = _run("#/customers/1/circuits/5", ["see", "it"], state="quiet", why="")
    assert "No alarms" in ran["it"]["screen"] and "it is not measured" in ran["it"]["screen"]
    assert "Read its ports" in ran["it"]["screen"] and "#/customers/1/access" in ran["it"]["links"]

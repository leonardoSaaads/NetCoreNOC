"""A broker's own access, as its page draws it, and the NOC's half on the customer's (ADRs #612,
#613). What is asserted is what keeps the two apart: the broker's page never shows a secret back
and sends one only when it was written; each side's switch asks who the person is before it lends,
and not before it stops."""

from __future__ import annotations

import time
from typing import Any

from test_signals_dom import BROKER, ME, NONE, SYSLOG, WATCH, WIRING

from netcorenoc.engine.watch import access

import domdriver
from domdriver import dom_test

BASE = "/api/brokers/7"
CAN: Any = ME["capabilities"]
ADMIN: dict[str, Any] = dict(ME) | {
    "capabilities": [*CAN, "config.read", "config.write"],
    "two_factor": {"enrolled": True},
}
V3 = {
    **{"id": 3, "ref": "a", "name": "Core", "kind": "snmp_v3", "host": "10.0.0.0/24", "port": 161},
    **{"protocol_version": "v3", "about": "noc · SHA-256 · AES-128", "enabled": True},
    **{"version": 1, "elements": 3, "used_at": time.time() - 60},
}
SHARE = {"customer": "Planalto", "offered": False, "offered_by": "", "taken": False, "on": False}


def _access(*accesses: dict[str, Any], **share: Any) -> dict[str, Any]:
    return {
        "broker_id": 7,
        "accesses": list(accesses),
        "share": SHARE | share,
        "collector": None,
        **access.describe(),
    }


def _routes(**more: Any) -> dict[str, Any]:
    return {
        "/api/me": ADMIN,
        "/api/brokers": {"brokers": [BROKER], "intakes": ["port"], "trap_port": 162},
        BASE: {"status": 200, "json": BROKER},
        f"{BASE}/signals": {
            "watch": WATCH,
            "syslog": SYSLOG | {"counts": NONE},
            "wiring": WIRING | {"on": True, "readable": 0},
        },
        f"{BASE}/access": _access(V3),
        **more,
    }


WHO = (
    ["type", "Username", "adm"],
    ["type", "Password", "a-long-password"],
    ["type", "Authenticator code", "123456"],
)
PROOF = {"username": "adm", "password": "a-long-password", "otp": "123456"}


def _run(routes: dict[str, Any], at: str, *steps: list[Any]) -> dict[str, Any]:
    return domdriver.run_scenario("plugins", {"routes": routes, "at": at, "steps": list(steps)})


@dom_test
def test_the_page_says_who_signs_in_and_never_with_what() -> None:
    screen = _run(_routes(), "#/brokers/7/access", ["see", "page"])["page"]["screen"]
    assert "Core" in screen and "10.0.0.0/24" in screen and "noc · SHA-256 · AES-128" in screen
    assert "Not allowed. The NOC uses only its own credentials." in screen


@dom_test
def test_an_snmpv1_access_is_written_with_the_person_confirming() -> None:
    routes = _routes(**{f"POST {BASE}/access": _access(V3)})
    ran = _run(
        routes,
        "#/brokers/7/access",
        ["press", "Add access"],
        ["press", "SNMPv1 / v2c"],
        ["type", "Address or network", " 10.9.0.0/16 "],
        ["choose", "Version", "v1"],
        ["type", "Community", "ro-words"],
        *WHO,
        ["submit", ".modal-form"],
        ["see", "after"],
    )
    sent = ran["posts"]
    body: dict[str, Any] = {
        "name": "",
        "kind": "snmp_community",
        "host": "10.9.0.0/16",
        "port": None,
    }
    body |= {"version": "v1", "enabled": True, "fields": {"community": "ro-words"}}
    assert sent == [{"path": f"{BASE}/access", "body": body | {"stepup": PROOF}}]
    assert "Address or network" not in ran["after"]["screen"], "the window closed"


@dom_test
def test_a_kept_secret_is_not_sent_and_moving_it_asks_for_a_new_one() -> None:
    routes = _routes(**{f"POST {BASE}/access/3": _access(V3)})
    renamed = _run(
        routes,
        "#/brokers/7/access",
        ["press", "Change"],
        ["see", "form"],
        ["type", "Name (optional)", "Backbone"],
        *WHO,
        ["submit", ".modal-form"],
    )
    assert "noc · SHA-256 · AES-128 — kept as it is." in renamed["form"]["screen"]
    assert renamed["posts"][0]["body"]["fields"] is None
    moved = _run(
        routes,
        "#/brokers/7/access",
        ["press", "Change"],
        ["type", "Address or network", "10.3.0.1"],
        ["see", "form"],
    )
    assert "Authentication password" in moved["form"]["screen"]
    assert "kept as it is" not in moved["form"]["screen"]


@dom_test
def test_the_broker_offers_with_a_proof_and_stops_without_one() -> None:
    offered = _access(V3, offered=True, offered_by="adm")
    routes = _routes(**{f"POST {BASE}/share": offered})
    ran = _run(
        routes,
        "#/brokers/7/access",
        ["press", "Off"],
        *WHO,
        ["submit", ".modal-form"],
        ["see", "offered"],
        ["press", "Allowed"],
    )
    said = "Allowed by adm. A custodian of Planalto has yet to turn it on."
    assert said in ran["offered"]["screen"]
    assert [p["body"] for p in ran["posts"]] == [{"on": True, "stepup": PROOF}, {"on": False}]


@dom_test
def test_a_test_says_which_device_answered_and_why_one_did_not() -> None:
    results = [
        {"ip": "10.0.0.1", "ok": True, "name": "core-1", "about": "IOS XR", "error": ""},
        {"ip": "10.0.0.2", "ok": False, "name": "", "about": "", "error": "wrong privacy password"},
    ]
    routes = _routes(**{f"POST {BASE}/access/3/test": {"results": results}})
    ran = _run(routes, "#/brokers/7/access", ["press", "Test"], ["see", "said"])
    assert "10.0.0.1 core-1" in ran["said"]["screen"]
    assert "wrong privacy password" in ran["said"]["screen"]


@dom_test
def test_the_cables_ask_for_the_brokers_own_access_and_not_the_nocs() -> None:
    home = _run(_routes(), "#/brokers/7", ["see", "home"])["home"]
    assert "It has no SNMP access to its elements yet. Add one" in home["screen"]
    assert "#/brokers/7/access" in home["links"]
    noc = [link for link in home["links"] if (link or "").startswith("#/customers/")]
    assert noc == ["#/customers/1"], "whose broker it is, and not that customer's Access"


@dom_test
def test_the_collector_is_given_a_token_and_never_the_devices_password() -> None:
    gnmi = V3 | {"kind": "gnmi", "protocol_version": "TLS", "about": "telemetry", "port": 57400}
    token = {"token": "ncg_shown-once", "collector": {"seen_at": None, "created_at": 1.0}}
    routes = _routes(**{f"{BASE}/access": _access(gnmi), f"POST {BASE}/collector": token})
    ran = _run(
        routes,
        "#/brokers/7",
        ["press", "Set up"],
        ["see", "steps"],
        ["press", "Create the token"],
        *WHO,
        ["submit", ".modal-form"],
        ["see", "after"],
    )
    assert "Its access" in ran["steps"]["screen"] and "/proxy/gnmic.yaml" in ran["steps"]["screen"]
    assert "NETCORENOC_TOKEN=ncg_shown-once" in ran["after"]["screen"]
    assert "PASSWORD" not in ran["after"]["screen"]
    assert ran["posts"] == [{"path": f"{BASE}/collector", "body": {"on": True, "stepup": PROOF}}]


NOC = "/api/noc/customers/1"


def _customer(may_change: bool = True, **broker: Any) -> dict[str, Any]:
    lent = {
        **{"id": 7, "name": "Planalto POP", "enabled": True, "remote": False, "kinds": ["snmp_v3"]},
        **{"elements": 3, "readable": 2, "offered": True, "taken": False, "taken_by": ""},
        "on": False,
    }
    book = {
        **{"id": 1, "name": "Planalto", "workbook": [], "docs": [], "circuits": 0, "actions": []},
        **{"instructions": "", "element_count": 3, "open_cases": 0, "circuit_statuses": []},
    }
    me = ADMIN | {"capabilities": [*ADMIN["capabilities"], "cases.read"]}
    brokers = {"brokers": [lent | broker], "may_change": may_change}
    return _routes(
        **{
            "/api/me": me,
            "/api/noc/customers": {"customers": []},
            NOC: book,
            f"{NOC}/brokers": brokers,
        }
    )


@dom_test
def test_the_noc_turns_on_what_the_broker_offers_and_is_told_what_is_missing() -> None:
    routes = _customer()
    on = {"brokers": [routes[f"{NOC}/brokers"]["brokers"][0] | {"taken": True, "on": True}]}
    routes[f"POST {NOC}/brokers/7"] = on | {"may_change": True}
    ran = _run(
        routes,
        "#/customers/1/access",
        ["see", "ready"],
        ["press", "Off"],
        *WHO,
        ["submit", ".modal-form"],
        ["see", "on"],
        ["press", "On"],
    )
    assert "Allowed by the broker: ready to use" in ran["ready"]["screen"]
    assert "2 of 3 readable" in ran["ready"]["screen"] and "In use" in ran["on"]["screen"]
    assert [p["body"] for p in ran["posts"]] == [{"on": True, "stepup": PROOF}, {"on": False}]
    refused = _run(_customer(offered=False), "#/customers/1/access", ["see", "s"])
    assert "Not allowed by the broker's admin" in refused["s"]["screen"]

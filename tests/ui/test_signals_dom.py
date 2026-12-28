"""How a broker hears its devices, on its page (ADRs #605-#608), what they logged where it is read,
and who they are wired to: on the element and on the map."""

from __future__ import annotations

from typing import Any

from test_noc_dom import _case_routes

from netcorenoc.engine.watch import access
from netcorenoc.store import Store

import domdriver
from domdriver import dom_test

ME = {
    "user": "adm",
    "user_id": 2,
    "role": "admin",
    "capabilities": ["stats.read", "self.read", "brokers.read", "brokers.write", "syslog.read"],
    "scope": {"scoped": False, "ne_count": None},
}
BROKER = {
    "id": 7,
    "name": "Planalto",
    "slug": "planalto",
    "intake": "port",
    "udp_port": 1163,
    "enabled": True,
    "is_default": False,
    "organization_id": 1,
    "customer": "Planalto",
    "networks": [],
    "status": "live",
    "elements": 3,
}
NONE = {"taken": 0, "off": 0, "level": 0, "quota": 0, "alarms": 0}
WATCH = {"on": True, "every_s": 60, "after": 3, "answering": 1, "silent": 1, "never": 1, "off": 0}
SYSLOG = {"on": True, "level": 5, "per_s": 100, "messages": 0}
WIRING: dict[str, Any] = {
    "on": False,
    "waiting": False,
    "elements": 3,
    "readable": 3,
    "cables": 0,
    "at": None,
    "read": 0,
    "strangers": [],
    "failed": [],
}
LINE = {
    "id": 4,
    "device": "10.0.0.7",
    "severity": 4,
    "program": "chassisd",
    "text": "Fan tray 2 has failed (rpm 0)",
    "n": 12,
    "first_at": 1.0,
    "last_at": 2.0,
}


def _routes(**syslog: Any) -> dict[str, Any]:
    signals = {"watch": WATCH, "syslog": SYSLOG | {"counts": NONE} | syslog, "wiring": WIRING}
    return {
        "/api/me": ME,
        "/api/brokers": {"brokers": [BROKER], "intakes": ["port"], "trap_port": 162},
        "/api/brokers/7": {"status": 200, "json": BROKER},  # it has a `status` of its own
        "/api/brokers/7/signals": signals,
        "/api/brokers/7/access": {"accesses": [], "collector": None, **access.describe()},
        "POST /api/brokers/7/signals": signals,
        "/api/brokers/7/syslog": {"lines": [LINE], "messages": []},
    }


def _run(routes: dict[str, Any], at: str, *steps: list[Any]) -> dict[str, Any]:
    return domdriver.run_scenario("plugins", {"routes": routes, "at": at, "steps": list(steps)})


@dom_test
def test_who_answers_is_counted_and_a_switch_saves_at_once() -> None:
    ran = _run(_routes(), "#/brokers/7", ["see", "home"], ["press", "On"], ["see", "after"])
    screen = ran["home"]["screen"]
    assert "Who answers" in screen and "1 not answering" in screen
    sent = {"on": False, "every_s": 60, "after": 3}
    assert ran["posts"] == [{"path": "/api/brokers/7/signals", "body": {"watch": sent}}]


@dom_test
def test_a_line_that_came_is_made_an_alarm_without_writing_a_pattern() -> None:
    routes = _routes(counts=NONE | {"taken": 40, "quota": 3})
    found = {"line": LINE["text"], "named": {"slot": "2"}, "says": "raise"}
    routes["POST /api/brokers/7/syslog/try"] = {
        "tried": 1,
        "raise": 1,
        "clear": 0,
        "found": [found],
    }
    routes["POST /api/brokers/7/syslog/messages"] = {"id": 1}
    ran = _run(
        routes,
        "#/brokers/7",
        ["see", "home"],
        ["press", "40 lines"],
        ["see", "lines"],
        ["press", "Make it an alarm"],
        ["see", "form"],
        ["type", "Name", "Fan failed"],
        ["submit", ".modal-form"],
        ["see", "after"],
    )
    assert "3 over the quota" in ran["home"]["screen"]
    assert "Fan tray 2 has failed" in ran["lines"]["screen"] and "× 12" in ran["lines"]["screen"]  # noqa: RUF001
    assert "1 raised, 0 cleared, of 1 line kept" in ran["form"]["screen"]
    assert "slot = 2" in ran["form"]["screen"]
    saved = [p["body"] for p in ran["posts"] if p["path"].endswith("/messages")]
    message = {"name": "Fan failed", "severity": "major", "clear": ""}
    assert saved == [message | {"raise": "Fan tray {slot} has failed"}]
    assert "Newest lines that are no alarm" in ran["after"]["screen"], "back where it began"


@dom_test
def test_every_broker_says_where_its_traps_go_and_opens_what_it_accepts() -> None:
    """ADR #612: receiving is *Traps*, reading is *Access*; whatever the way its traps arrive."""
    ways = {"port": ":1163", "cidr": ":162", "proxy": "to its proxy, which passes them on"}
    for intake, told in ways.items():
        routes = _routes()
        broker = BROKER | {"intake": intake, "udp_port": 1163 if intake == "port" else None}
        routes["/api/brokers"] = routes["/api/brokers"] | {"brokers": [broker]}
        routes["/api/brokers/7"] = {"status": 200, "json": broker}
        home = _run(routes, "#/brokers/7", ["see", "home"])["home"]
        assert "SNMP traps" in home["screen"] and told in home["screen"], intake
        assert "Set up" in home["screen"] and "#/brokers/7/snmp" in home["links"], intake


@dom_test
def test_gnmi_is_four_steps_with_this_brokers_address() -> None:
    ran = _run(_routes(), "#/brokers/7", ["press", "Set up"], ["see", "steps"])
    screen = ran["steps"]["screen"]
    assert "/proxy/gnmic.yaml" in screen and "Trap forwarders" in screen
    assert "Set port: 1163 in the file first." in screen
    assert "Add a gNMI access to this broker" in screen, "its own access comes first"
    assert "gnmic --config gnmic.yaml subscribe" in screen


@dom_test
async def test_a_case_shows_what_its_devices_logged_beside_its_files(store: Store) -> None:
    tables, sid = await _case_routes(store)
    routes = dict(tables["editor"])
    here = f"/api/noc/cases/{sid}"
    routes[f"{here}/files"] = {"files": []}
    lines = [LINE | {"id": n, "text": f"line {n}"} for n in range(1, 11)]
    routes[f"{here}/log"] = lines
    at = here.replace("/api/noc", "#")
    ran = _run(
        routes, at, ["press", "Files"], ["see", "few"], ["press", "Show all 10"], ["see", "all"]
    )
    few, every = ran["few"]["screen"], ran["all"]["screen"]
    assert "What its devices logged · 10" in few and "line 10" in few and "line 2 " not in few
    assert "line 2" in every and "10.0.0.7" in every


@dom_test
def test_the_wiring_is_read_when_it_is_switched_on_and_says_what_it_missed() -> None:
    routes = _routes() | {}
    quiet = routes["/api/brokers/7/signals"]
    routes["/api/brokers/7/signals"] = quiet | {"wiring": WIRING}
    reading = WIRING | {"on": True, "waiting": True}
    routes["POST /api/brokers/7/signals"] = quiet | {"wiring": reading}
    done = reading | {
        "waiting": False,
        "cables": 1,
        "at": 5.0,
        "read": 2,
        "strangers": ["isp-pe-9"],
        "failed": [{"ne_id": 3, "device": "10.0.0.9", "why": "no answer: timed out"}],
    }
    ran = _run(
        routes,
        "#/brokers/7",
        ["see", "before"],
        ["press", "Off"],
        ["see", "reading"],
        ["answer", "/api/brokers/7/signals", quiet | {"wiring": done}],
        ["tick", 2000],
        ["see", "after"],
    )
    assert "read the cables from the devices" in ran["before"]["screen"]
    assert ran["posts"] == [
        {"path": "/api/brokers/7/signals", "body": {"wiring": {"on": True, "now": True}}}
    ]
    assert "Reading…" in ran["reading"]["buttons"]
    after = ran["after"]["screen"]
    assert "1 cable" in after and "2 of 3 read" in after
    assert "1 not read · 1 neighbour not here" in after and "isp-pe-9" in after
    assert "Read now" in ran["after"]["buttons"]


@dom_test
async def test_an_element_shows_its_cables_and_the_map_draws_them(routes: dict[str, Any]) -> None:
    here = dict(routes["admin"])
    first, second = here["/api/graph"]["json"]["nodes"][:2]
    ne_id, other = first["id"], second["id"]
    cable = {
        "said": [
            {"id": 5, "source": "lldp", "seen_at": 5.0},
            {"id": 7, "source": "hand", "seen_at": 4.0},
        ],
        "ne_id": other,
        "device": "agg-b",
        "port": "xe-0/0/1",
        "far_port": "Gi0/2",
    }
    element = {"ne_id": ne_id, "device": first["ip"], "broker_id": 1, "cables": [cable]}
    here[f"/api/elements/{ne_id}"] = element
    here[f"POST /api/elements/{ne_id}/cables"] = {"id": 6}
    here[f"DELETE /api/elements/{ne_id}/cables/7"] = {"ok": True}
    drawn = here["/api/graph"]["json"] | {"cables": [{"a_id": ne_id, "b_id": other, "n": 2}]}
    here["/api/graph"] = {"status": 200, "json": drawn}
    here["/api/inventory?broker_id=1"] = here["/api/inventory"]
    ran = _run(
        here,
        f"#/entities?ne={ne_id}",
        ["see", "open"],
        ["press", "Add"],
        ["type", "Its port", "xe-0/0/2"],
        ["type", "Goes to", second["ip"]],
        ["submit", ".modal-form"],
        ["see", "after"],
        ["press", "Remove the cable to agg-b"],
        ["see", "removed"],
    )
    screen = ran["open"]["screen"]
    assert "Cables" in screen and "xe-0/0/1" in screen and "Gi0/2" in screen
    assert "LLDP" in screen and "by hand" in screen  # one cable, and both that say so
    assert "err" not in ran["removed"].get("alerts", [])
    sent = [p["body"] for p in ran["posts"] if p["path"].endswith("/cables")]
    assert sent == [{"port": "xe-0/0/2", "far_id": other, "far_port": ""}]
    ran = _run(here, "#/graph", ["see", "wired"], ["press", "Learned"], ["see", "learned"])
    assert "2 cables" in ran["wired"]["screen"]
    assert "learned relationship" in ran["learned"]["screen"]

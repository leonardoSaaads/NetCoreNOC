"""ADR #614 — which interface a circuit's path means, where its light is read, and what it says.

The first two are where a mistake would tell a customer that a circuit is well while it is down, so
what is not certain is not chosen. The objects are the vendors' own, with values as they send them.
"""

from __future__ import annotations

from typing import Any

import pytest

from netcorenoc.engine.noc import circuitstate, impact
from netcorenoc.engine.watch import interfaces, optics
from netcorenoc.engine.watch.interfaces import Interface

HUAWEI = [
    Interface(5, "GigabitEthernet0/0/1", "GigabitEthernet0/0/1", "to CORP-77 (client)"),
    Interface(6, "XGigabitEthernet0/0/1", "XGigabitEthernet0/0/1", ""),
    Interface(7, "GigabitEthernet0/0/11", "GigabitEthernet0/0/11", "LON-4471A primary"),
    Interface(8, "GigabitEthernet0/0/12", "GigabitEthernet0/0/12", "LON-4471B"),
    Interface(9, "Eth-Trunk1", "Eth-Trunk1", "LAG"),
]


@pytest.mark.parametrize(
    ("asked", "index"),
    [
        ("GigabitEthernet0/0/1", 5),
        ("gigabitethernet0/0/11", 7),
        ("Gi0/0/1", 5),
        ("XGi0/0/1", 6),
        ("0/0/1", None),  # two have that place: neither is chosen
        ("0/0/12", 8),
        ("GE 0/0/12", 8),
        ("LON-4471A", 7),
        ("LON-4471", None),  # part of two names is no name
        ("LAG", None),  # too short to name a port
        ("0/0/99", None),
        ("", None),
    ],
)
def test_the_port_a_path_means(asked: str, index: int | None) -> None:
    found = interfaces.find(asked, HUAWEI)
    assert (found and found.index) == index


ENT_NAME, SENSOR = "1.3.6.1.2.1.47.1.1.1.1.7", "1.3.6.1.4.1.9.9.91.1.1.1.1"


def _maker(number: int) -> dict[str, Any]:
    return {optics.SYS_OBJECT_ID: f"1.3.6.1.4.1.{number}.1.1"}


@pytest.mark.parametrize(
    ("told", "port", "answer", "rx", "tx"),
    [
        pytest.param(
            _maker(2636),
            Interface(530, "et-0/0/1", "et-0/0/1", ""),
            {"1.3.6.1.4.1.2636.3.60.1.1.1.1.5.530": -734},
            -7.34,
            None,
            id="juniper, by interface",
        ),
        pytest.param(
            _maker(6527),
            Interface(35684352, "1/1/3", "1/1/3, 10-Gig Ethernet", ""),
            {
                "1.3.6.1.4.1.6527.3.1.2.2.4.31.1.21.1.35684352": 1000,  # tenths of a microwatt
                "1.3.6.1.4.1.6527.3.1.2.2.4.31.1.16.1.35684352": 0,
            },
            -10.0,
            optics.DARK_DBM,
            id="nokia, in watts",
        ),
        pytest.param(
            _maker(2011) | {f"{ENT_NAME}.67108873": b"GigabitEthernet0/0/1",
                            f"{ENT_NAME}.67108874": b"GigabitEthernet0/0/11"},
            Interface(5, "GigabitEthernet0/0/1", "GigabitEthernet0/0/1", ""),
            {"1.3.6.1.4.1.2011.5.25.31.1.1.3.1.8.67108873": -512,
             "1.3.6.1.4.1.2011.5.25.31.1.1.3.1.9.67108873": -190},
            -5.12,
            -1.9,
            id="huawei, by the entity with that very name",
        ),
        pytest.param(
            _maker(9)
            | {
                f"{ENT_NAME}.1101": b"Te1/1/1 Receive Power Sensor",
                f"{ENT_NAME}.1102": b"Te1/1/1 Transmit Power Sensor",
                f"{ENT_NAME}.1103": b"Te1/1/1 Module Temperature Sensor",
                f"{ENT_NAME}.1201": b"Te1/1/10 Receive Power Sensor",
                **{f"{SENSOR}.1.{row}": 14 for row in (1101, 1102, 1201)},
                f"{SENSOR}.1.1103": 8,
                **{f"{SENSOR}.2.{row}": 9 for row in (1101, 1102, 1201)},
                **{f"{SENSOR}.3.{row}": 1 for row in (1101, 1102, 1201)},
            },
            Interface(9, "Te1/1/1", "TenGigabitEthernet1/1/1", ""),
            {f"{SENSOR}.4.1101": -83, f"{SENSOR}.4.1102": -21, f"{SENSOR}.4.1201": -300},
            -8.3,
            -2.1,
            id="cisco, by the sensor's name and not its neighbour's",
        ),
        pytest.param(
            _maker(14988), Interface(2, "ether2", "ether2", ""), {}, None, None, id="copper"
        ),
    ],
)  # fmt: skip
def test_where_a_ports_light_is_read(
    told: dict[str, Any], port: Interface, answer: dict[str, Any], rx: Any, tx: Any
) -> None:
    found = optics.objects(told, port)
    assert set(answer) >= {o for o in optics.look(found) if o in answer}
    assert (optics.power(answer, found, "rx"), optics.power(answer, found, "tx")) == (rx, tx)


# -- what the circuit says ------------------------------------------------------------------------

NOW = 10_000.0
NE = [
    {"id": 1, "ip": "10.0.0.1", "label": "core-a", "sys_name": "", "organization_id": 1},
    {"id": 2, "ip": "10.0.0.2", "label": "agg-b", "sys_name": "", "organization_id": 1},
]
PATH = [
    {"site": "", "segment": "", "fields": {"Device": "core-a", "Port": "xe-0/0/1"}},
    {"site": "", "segment": "", "fields": {"Device": "agg-b", "Port": "Gi0/2"}},
]


def _circuit(path: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": 5,
        "customer_id": 1,
        "customer": "Acme",
        "designation": "CID-1",
        "status": "",
        "cease_date": "",
        "a_end": "",
        "z_end": "",
        "path": path,
    }


def _port(ne_id: int, port: str, state: str = "up", ago: float = 30.0) -> dict[str, Any]:
    at = {"since": 9_000.0, "read_at": NOW - ago}
    return {"id": ne_id, "ne_id": ne_id, "port": port, "name": port, "state": state, **at}


def _is(
    ports: list[dict[str, Any]], path: Any = PATH, sees: Any = lambda _n: True
) -> tuple[str, str]:
    seen = circuitstate.view([_circuit(path)], NE, [], {}, ports, sees, NOW)[5].now
    return seen.state, seen.why


def test_what_a_circuit_says_is_what_is_known() -> None:
    a, b = _port(1, "xe-0/0/1"), _port(2, "Gi0/2")
    assert _is([a, b]) == ("up", "")
    assert _is([a]) == ("up", ""), "a port nobody watches is not counted against it"
    assert _is([a, _port(2, "Gi0/2", ago=400.0)]) == ("up", "1 of its 2 ports read")
    assert _is([a, _port(2, "Gi0/2", "down")]) == ("affected", "Gi0/2 on agg-b is down")
    assert _is([a, _port(2, "Gi0/2", "down", ago=400.0)])[0] == "up", "an old reading says nothing"
    assert _is([]) == ("quiet", "") == _is([_port(1, "xe-0/0/1", ago=400.0)])
    assert _is([], path=[]) == ("unknown", "")


def test_an_element_out_of_the_readers_scope_is_not_named() -> None:
    ports = [_port(1, "xe-0/0/1"), _port(2, "Gi0/2", "down")]
    state, why = _is(ports, sees=lambda ne_id: ne_id == 1)
    assert "agg-b" not in why and state == "up"


def test_the_ports_to_read_are_the_circuits_own_customers() -> None:
    names = impact.Names(NE)
    assert circuitstate.marks([_circuit(PATH)], names, {1: 1, 2: 1}) == {
        1: {"xe-0/0/1"},
        2: {"Gi0/2"},
    }
    assert circuitstate.marks([_circuit(PATH)], names, {1: 1, 2: 9}) == {1: {"xe-0/0/1"}}
    ceased = {**_circuit(PATH), "status": "Ceased"}
    assert circuitstate.marks([ceased], names, {1: 1, 2: 1}) == {}
    bare = _circuit([{"site": "", "segment": "", "fields": {"Device": "core-a"}}])
    assert circuitstate.marks([bare], names, {1: 1}) == {1: {"CID-1"}}, "looked for by its name"

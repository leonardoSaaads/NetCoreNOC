"""Where on an element an alarm is, as a command takes it (ADR #598)."""

from __future__ import annotations

import json

import pytest

from netcorenoc.ingest.vocabulary import known_oids, ports

IF_NAME = "1.3.6.1.2.1.31.1.1.1.1."


@pytest.mark.parametrize(
    ("interface", "place"),
    [
        ("Optics0/0/0/1", "0/0/0/1"),
        ("HundredGigE0/0/0/12.100", "0/0/0/12.100"),
        ("xe-0/0/1", "0/0/1"),
        ("25GE1/0/3", "1/0/3"),
        ("Port-channel10", "10"),
        ("ether5", "5"),
        ("1/2/L1", "1/2/L1"),
        ("mgmt", "mgmt"),
        ("", ""),
    ],
)
def test_the_place_is_the_name_without_its_kind(interface: str, place: str) -> None:
    assert ports.position(interface) == place


def test_the_first_alarm_that_names_its_port_says_where() -> None:
    named = {"instance": "40", "varbinds": [{"oid": f"{IF_NAME}40", "value": "Optics0/0/0/1"}]}
    bare = {"instance": "7", "varbinds": []}
    assert ports.of([bare, named]) == {
        "interface": "Optics0/0/0/1",
        "port": "0/0/0/1",
        "index": "40",
    }
    stored = {**named, "varbinds": json.dumps(named["varbinds"])}
    assert ports.of([stored])["port"] == "0/0/0/1", "as the database keeps them"


def test_an_index_alone_is_still_an_index_and_nothing_is_made_up() -> None:
    assert ports.of([{"instance": "7", "varbinds": []}]) == {
        "interface": None,
        "port": None,
        "index": "7",
    }
    nothing = {"interface": None, "port": None, "index": None}
    assert ports.of([{"instance": "a.b", "varbinds": None}]) == nothing == ports.of([])


def test_an_alarm_whose_instance_is_the_name_itself_says_its_row() -> None:
    named = [{"oid": f"{IF_NAME}17", "value": "1/2/L1"}]
    assert ports.of([{"instance": "1/2/L1", "varbinds": named}]) == {
        "interface": "1/2/L1",
        "port": "1/2/L1",
        "index": "17",
    }
    assert ports.of([{"instance": "x", "varbinds": "not json"}])["port"] is None


def test_the_kind_of_fault_is_no_part_of_the_port() -> None:
    named = [{"oid": f"{IF_NAME}1040", "value": "Optics0/0/0/1"}]
    for instance in ("1040 type 34", "Optics0/0/0/1 type 34"):
        where = ports.of([{"instance": instance, "varbinds": named}])
        assert where == {"interface": "Optics0/0/0/1", "port": "0/0/0/1", "index": "1040"}
        assert known_oids.port_name(instance, named) == "Optics0/0/0/1"
    assert known_oids.port_name("1040 type 34", []) is None

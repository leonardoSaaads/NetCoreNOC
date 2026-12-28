"""gNMI through gNMIc (ADR #607): the traps its SNMP output sends with the configuration this
appliance serves, captured from gNMIc itself, are read as the device's own."""

from __future__ import annotations

from typing import Any

import pytest
import yaml

from netcorenoc.ingest.vocabulary import ports, trappack
from netcorenoc.ingest.wire import forwarders, snmpconf
from netcorenoc.ingest.wire.events import TrapEvent
from netcorenoc.ingest.wire.receiver import parse_trap
from netcorenoc.proxy import package

DOWN, UP = "1.3.6.1.6.3.1.1.5.3", "1.3.6.1.6.3.1.1.5.4"
LOST, BACK = "1.3.6.1.2.1.15.0.2", "1.3.6.1.2.1.15.0.1"
TRUSTING = snmpconf.SnmpPolicy(forwarders=("192.0.2.9/32",))
#: One datagram each, as gNMIc (commit 31d3bbd) sent it: the target was 127.0.0.1.
PORT_DOWN = (
    "3081a302010104067075626c6963a78195020418065cda020100020100308186300e06082b06010201010300430203"
    "1d3017060a2b06010603010104010006092b0601060301010503300f060a2b060102010202010165020165301b060b"
    "2b060102011f0101010165040c65746865726e65742d312f31301a060a2b060102010202010200040c657468657"
    "26e65742d312f31301106092b060106031201030040047f000001"
)
PORT_UP = (
    "3081a302010104067075626c6963a78195020418065cdb020100020100308186300e06082b06010201010300430203"
    "823017060a2b06010603010104010006092b0601060301010504300f060a2b060102010202010165020165301b060b"
    "2b060102011f0101010165040c65746865726e65742d312f31301a060a2b060102010202010200040c657468657"
    "26e65742d312f31301106092b060106031201030040047f000001"
)
#: A device that publishes no ifindex: the port by its name alone.
NAMED_UP = (
    "307302010104067075626c6963a766020418065cd90201000201003058300e06082b06010201010300430201f43017"
    "060a2b06010603010104010006092b0601060301010504301a060a2b060102010202010200040c65746865726e6574"
    "2d312f32301106092b060106031201030040047f000001"
)
SESSION_LOST = (
    "306f02010104067075626c6963a762020418065cdc0201000201003054300e06082b06010201010300430203e73016"
    "060a2b06010603010104010006082b060102010f0002301706092b060102010f030107040a31302e3235352e302e32"
    "301106092b060106031201030040047f000001"
)
SESSION_BACK = (
    "306f02010104067075626c6963a762020418065cdd0201000201003054300e06082b060102010103004302044c3016"
    "060a2b06010603010104010006082b060102010f0001301706092b060102010f030107040a31302e3235352e302e32"
    "301106092b060106031201030040047f000001"
)


def _read(capture: str) -> TrapEvent:
    return forwarders.relay(parse_trap("192.0.2.9", bytes.fromhex(capture), 1.0), TRUSTING)


@pytest.mark.parametrize(
    ("capture", "oid", "instance"),
    [
        (PORT_DOWN, DOWN, "101"),
        (PORT_UP, UP, "101"),
        (NAMED_UP, UP, "ethernet-1/2"),
        (SESSION_LOST, LOST, "10.255.0.2"),
        (SESSION_BACK, BACK, "10.255.0.2"),
    ],
)
def test_what_gnmic_sends_is_the_devices_own_trap(capture: str, oid: str, instance: str) -> None:
    event = _read(capture)
    assert (event.device, event.trap_oid, event.instance) == ("127.0.0.1", oid, instance)


def test_a_session_that_comes_back_clears_the_one_that_was_lost() -> None:
    assert trappack.clear_pairs()[LOST] == BACK


def _alarm(capture: str) -> dict[str, Any]:
    event = _read(capture)
    return {"instance": event.instance, "varbinds": [vb.model_dump() for vb in event.varbinds]}


def test_a_routine_is_told_the_port_by_its_name_and_index() -> None:
    assert ports.of([_alarm(PORT_DOWN)]) == {
        "interface": "ethernet-1/1",
        "port": "1/1",
        "index": "101",
    }
    named = ports.of([_alarm(NAMED_UP)])
    assert named["port"] == "1/2" and not named["index"], "0 is no interface's index"


def test_the_configuration_served_holds_no_address_or_secret_of_anyone() -> None:
    document = yaml.safe_load(package.packaging_file("gnmic.yaml"))
    assert not {"username", "password", "targets", "skip-verify", "insecure"} & set(document)
    loader = document["loader"]
    assert (loader["type"], loader["token"]) == ("http", "${NETCORENOC_TOKEN}")
    assert loader["url"] == "${NETCORENOC_URL}/api/brokers/gnmi/targets"
    output = document["outputs"]["netcorenoc"]
    assert output["address"] == "${NETCORENOC}" and output["type"] == "snmp"
    for trap in output["traps"]:
        assert trap["bindings"][-1]["oid"] == f'"{forwarders.SNMP_TRAP_ADDRESS_OID}"'

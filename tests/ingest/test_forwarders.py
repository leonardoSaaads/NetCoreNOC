"""Trusted trap forwarders (ADR #546): a listed relay's trap is the device it names in
snmpTrapAddress.0 (RFC 3584 §3.1); anyone else's stays its UDP source's (DECISIONS v0.3 #21)."""

from __future__ import annotations

import asyncio

from netcorenoc.ingest.wire import forwarders, snmpconf
from netcorenoc.ingest.wire.events import TrapEvent
from netcorenoc.ingest.wire.receiver import QueueItem, TrapReceiver, parse_trap

import trap_replay

CLS = "1.3.6.1.4.1.8072.9999.0.2"
NAMED = {"oid": forwarders.SNMP_TRAP_ADDRESS_OID, "kind": "ip", "value": "10.10.10.101"}
TRUSTING = snmpconf.SnmpPolicy(forwarders=("192.0.2.0/24",))


def _wire(*varbinds: dict[str, str]) -> bytes:
    return trap_replay.encode_trap(CLS, list(varbinds), "public", 7)


def test_a_listed_forwarder_names_the_device() -> None:
    event = forwarders.relay(parse_trap("192.0.2.9", _wire(NAMED), 1.0), TRUSTING)
    assert event.device == "10.10.10.101"


def test_anyone_else_cannot_claim_another_address() -> None:
    event = forwarders.relay(parse_trap("198.51.100.4", _wire(NAMED), 1.0), TRUSTING)
    assert event.device == "198.51.100.4"  # spoofable: the claim stays a varbind
    plain = forwarders.relay(parse_trap("192.0.2.9", _wire(NAMED), 1.0), snmpconf.SnmpPolicy())
    assert plain.device == "192.0.2.9"  # no forwarder listed: nobody relays


def test_a_forwarder_without_a_usable_name_is_its_own_source() -> None:
    for value in ("0.0.0.0", "224.0.0.1"):
        bad = {**NAMED, "value": value}
        event = forwarders.relay(parse_trap("192.0.2.9", _wire(bad), 1.0), TRUSTING)
        assert event.device == "192.0.2.9"
    event = forwarders.relay(parse_trap("192.0.2.9", _wire(), 1.0), TRUSTING)
    assert event.device == "192.0.2.9"


def test_the_receiver_relays_with_the_policy_it_holds() -> None:
    async def run() -> TrapEvent:
        queue: asyncio.Queue[QueueItem] = asyncio.Queue()
        receiver = TrapReceiver(queue, policy=TRUSTING)
        receiver.datagram_received(_wire(NAMED), ("192.0.2.9", 40000), 5.0)
        item = queue.get_nowait()
        assert isinstance(item, TrapEvent)
        return item

    assert asyncio.run(run()).device == "10.10.10.101"


def test_forwarders_survive_the_stored_document_and_are_appliance_wide() -> None:
    stored = snmpconf.to_document(TRUSTING)
    policy, problems = snmpconf.from_document(stored)
    assert problems == [] and policy.forwarders == ("192.0.2.0/24",)
    other = snmpconf.SnmpPolicy(v1=False)
    assert snmpconf.union(TRUSTING, [other]).forwarders == ("192.0.2.0/24",)
    assert "1 trap forwarder(s)" in snmpconf.describe(TRUSTING)
    bad = snmpconf.SnmpPolicy(forwarders=("not-a-network",))
    assert any("not-a-network" in p for p in snmpconf.policy_problems(bad))


def test_the_address_a_forwarder_appends_is_never_the_instance() -> None:
    event_id = {"oid": "1.3.6.1.4.1.8072.9999.1.1", "kind": "str", "value": "1004"}
    forwarded = parse_trap("192.0.2.9", _wire(NAMED, event_id), 1.0)
    assert forwarded.instance == "1004"  # the event's own id, not the device it names
    bare = parse_trap("192.0.2.9", _wire(NAMED), 1.0)
    assert bare.instance == "10.10.10.101"  # nothing else in it: as before (a v1 trap's agent)

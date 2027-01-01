"""Syslog, from the datagram to a line (ADR #606): the gate at the socket, the reader, the messages.

What each vendor writes is quoted from its own message reference, so a test here is a line an
operator will really see.
"""

from __future__ import annotations

import time

import pytest

from netcorenoc.ingest.pipeline import records
from netcorenoc.ingest.vocabulary import own, syslogpack
from netcorenoc.ingest.wire import forwarders, snmpconf, sysgate, sysline

LINK_DOWN, LINK_UP = "1.3.6.1.6.3.1.1.5.3", "1.3.6.1.6.3.1.1.5.4"
BGP_DOWN, BGP_UP = "1.3.6.1.2.1.15.7.2", "1.3.6.1.2.1.15.7.1"


def gate(per_s: float = 100.0, level: int = 5, on: bool = True) -> sysgate.Gate:
    return sysgate.Gate({"default": [1, on, level, per_s]})


def test_a_broker_takes_no_syslog_until_it_is_switched_on() -> None:
    closed = sysgate.Gate()
    assert not closed.takes(b"<11>x", "10.0.0.1", 0.0)
    assert closed.counts == {1: [0, 1, 0, 0]}, "and says how many were turned away"


@pytest.mark.parametrize(
    ("datagram", "taken"),
    [
        (b"<187>x", True),  # local7.err
        (b"<189>x", True),  # local7.notice, the level set
        (b"<190>x", False),  # local7.info
        (b"<999>x", True),  # no such priority: read as a notice (RFC 3164 §4.3.3)
        (b"<x>y", True),
    ],
)
def test_only_a_line_as_serious_as_the_broker_asks_comes_in(datagram: bytes, taken: bool) -> None:
    assert gate().takes(datagram, "10.0.0.1", 0.0) is taken


def test_a_device_in_a_loop_leaves_room_for_the_others_and_for_what_is_serious() -> None:
    """The quota is the broker's; one device has at most half, and the last quarter is for errors:
    a flood of notices is what a fault often looks like."""
    held = gate(per_s=20)  # 100 lines at once
    loud = sum(held.takes(b"<189>x", "10.0.0.1", 0.0) for _ in range(500))
    other = sum(held.takes(b"<189>x", "10.0.0.2", 0.0) for _ in range(500))
    serious = sum(held.takes(b"<187>x", "10.0.0.3", 0.0) for _ in range(500))
    assert loud == 50, "half of the quota and no more"
    assert other >= 20, "the quiet device is still heard"
    assert serious >= 20, "and an error gets through a flood of notices"
    assert loud + other + serious == 100
    later = sum(held.takes(b"<189>x", "10.0.0.1", 60.0) for _ in range(500))
    assert later == 50, "the quota comes back"


def test_each_port_and_range_has_its_own_brokers_policy() -> None:
    held = sysgate.Gate(
        {
            "default": [1, False, 5, 100],
            "ports": {"1163": [2, True, 3, 100]},
            "nets": [["10.9.0.0/16", [3, True, 7, 100]], ["10.0.0.0/8", [4, False, 5, 100]]],
        }
    )
    assert held.takes(b"<187>x", "192.0.2.1", 0.0, 1163)
    assert not held.takes(b"<189>x", "192.0.2.1", 0.0, 1163), "level 3 there"
    assert held.takes(b"<191>x", "10.9.1.1", 0.0), "the longest range"
    assert not held.takes(b"<187>x", "10.8.1.1", 0.0)
    assert not held.takes(b"<187>x", "192.0.2.1", 0.0)
    assert {b: c[0] for b, c in held.counts.items()} == {1: 0, 2: 1, 3: 1, 4: 0}


CISCO = (
    b"<187>2914: core-sp1: Mar  1 18:46:11.201: %LINK-3-UPDOWN: Interface GigabitEthernet0/1, "
    b"changed state to down"
)
JUNOS = (
    b"<28>1 2026-12-28T10:00:00.123Z pe-rj1 mib2d 4871 SNMP_TRAP_LINK_DOWN [junos@2636.1.1.1.2.21 "
    b'snmp-interface-index="509"] ifIndex 509, ifAdminStatus up(1), ifOperStatus down(2), '
    b"ifName et-0/0/12"
)
HUAWEI = (
    b"<186>Dec 28 2026 10:00:00-03:00 NE40-01 %%01IFNET/2/linkDown_active(l)[52]:The interface "
    b"status changes. (ifName=GigabitEthernet0/3/1, AdminStatus=UP, OperStatus=DOWN)"
)


@pytest.mark.parametrize(
    ("datagram", "kind", "oid", "named"),
    [
        (CISCO, "raise", LINK_DOWN, {"port": "GigabitEthernet0/1"}),
        (CISCO.replace(b"to down", b"to up"), "clear", LINK_DOWN, {"port": "GigabitEthernet0/1"}),
        (JUNOS, "raise", LINK_DOWN, {"port": "et-0/0/12"}),
        (HUAWEI, "raise", LINK_DOWN, {"port": "GigabitEthernet0/3/1"}),
        (
            b"<189>45: Dec 28 10:00:00: %BGP-5-ADJCHANGE: neighbor 10.255.0.2 Down BGP "
            b"Notification sent",
            "raise",
            BGP_DOWN,
            {"peer": "10.255.0.2"},
        ),
        (
            b"<189>46: Dec 28 10:00:00: %BGP-5-ADJCHANGE: neighbor 10.255.0.2 Up",
            "clear",
            BGP_DOWN,
            {"peer": "10.255.0.2"},
        ),
        # ADR #621: a concentrator without its RADIUS, in accel-ppp's (and VyOS's) own words, and
        # FreeRADIUS without the server it passes requests to.
        (
            b"<28>Dec 30 21:02:38 bng-01 accel-pppd: radius: server(1) not responding",
            "raise",
            f"{own.SYSLOG}.1.11",
            {"server": "1"},
        ),
        (
            b"<29>Dec 30 21:02:38 aaa radiusd[9]: Marking home server 192.0.2.5 port 1812 alive",
            "clear",
            f"{own.SYSLOG}.1.12",
            {"server": "192.0.2.5"},
        ),
    ],
)
def test_the_shipped_messages_read_each_vendors_line(
    datagram: bytes, kind: str, oid: str, named: dict[str, str]
) -> None:
    line = syslogpack.plain(sysline.read("10.0.0.1", datagram, 1.0).text)
    hits = [(m, m.read(line, line.lower())) for m in syslogpack.shipped()]
    found = [(m.oid, hit) for m, hit in hits if hit is not None]
    assert found == [(oid, (kind, named))], line


def test_a_line_is_read_whatever_follows_its_priority() -> None:
    line = sysline.read("10.0.0.1", CISCO, 5.0)
    assert (line.severity, line.facility, line.ts) == (3, 23, 5.0)
    assert "LINK-3-UPDOWN" in line.text
    junos = sysline.read("10.0.0.1", JUNOS, 5.0)
    assert (junos.host, junos.program) == ("pe-rj1", "mib2d")
    for odd in (b"<13>", b"<13>\xff\xfe\x00", b"<13>1 - - - - -", b"<13>" + b"x " * 60_000):
        assert len(sysline.read("10.0.0.1", odd, 1.0).text) <= 1024


@pytest.mark.parametrize(
    ("text", "why"),
    [
        ("", "write the message"),
        ("{port} is down", "begin with a few letters"),
        ("interface {port}{slot} down", "need some text between"),
        ("interface {port} and {port}", "used once"),
        ("interface {what...} down", "goes last"),
        ("interface {Port} down", "inside braces"),
        ("interface " + "x" * 400, "at most"),
    ],
)
def test_a_message_that_cannot_be_used_says_why(text: str, why: str) -> None:
    with pytest.raises(syslogpack.TemplateError, match=why):
        syslogpack.compile_template(text)


def test_a_clear_names_what_the_raise_names() -> None:
    row = {"name": "Fan", "severity": "minor", "raise": ["Fan {slot} failed"], "clear": ["Fan ok"]}
    with pytest.raises(syslogpack.TemplateError, match="same things in braces"):
        syslogpack.build("1.2", "1.2.0", row)


def test_no_line_makes_reading_slow() -> None:
    """The messages are texts to find in order, never a pattern: a line made to be slow is not."""
    message = syslogpack.compile_template("fault {a} at {*} of {b} near {rest...}")
    line = "fault x at " + "fault x at of " * 5_000
    start = time.perf_counter()
    for _ in range(20):
        message.read(line, line)
    assert time.perf_counter() - start < 0.5


def test_every_shipped_message_has_a_name_in_the_catalogue() -> None:
    oids = [m.oid for m in syslogpack.shipped()]
    assert len(set(oids)) == len(oids)
    named = {oid for oid, _name, _severity in syslogpack.notifications()}
    assert named and all(own.is_own(oid) for oid in named)


def test_a_line_crosses_the_decoders_pipe_unchanged() -> None:
    line = sysline.read("10.0.0.1", JUNOS, 5.0).model_copy(update={"port": 1163, "broker": 2})
    assert records.load(records.encode(line)) == line


def test_a_relay_an_admin_trusts_names_the_device() -> None:
    """A central rsyslog forwards its devices' lines: the host it names is the device."""
    datagram = b"<187>1 2026-12-28T10:00:00Z 10.7.0.9 kernel - - - boom"
    line = sysline.read("10.0.0.250", datagram, 1.0)
    trusted = snmpconf.SnmpPolicy(forwarders=("10.0.0.250/32",))
    assert forwarders.relay_line(line, trusted).device == "10.7.0.9"
    assert forwarders.relay_line(line, snmpconf.SnmpPolicy()).device == "10.0.0.250"
    named = line.model_copy(update={"host": "router-1"})
    assert forwarders.relay_line(named, trusted).device == "10.0.0.250", "a name is no address"

"""Whose address a trap is (ADR #546): its UDP source, or the device a trusted forwarder names.

A trap's device is the address it came from, never an address it claims (DECISIONS v0.3 #21): a
claim in the PDU is spoofable. Between a device and this appliance, though, a trap may pass through
an SNMP forwarder — an aggregator, `snmptrapd` forwarding, another NMS — and RFC 3584 §3.1 has the
forwarder name the original agent in ``snmpTrapAddress.0``. From a forwarder the admin listed in
the broker → Traps (and only from one), that name is the device; from anyone else it stays a
varbind.

A load balancer that rewrites source addresses (SNAT) is no forwarder: it adds nothing to the PDU,
and the device's address is gone before the trap arrives. Availability warns about that case
(`crosscutting/process/hostnet.py`): keep the source on the way in, or send through the broker
proxy.
"""

from __future__ import annotations

import ipaddress

from netcorenoc.ingest.wire import snmpconf
from netcorenoc.ingest.wire.events import SyslogLine, TrapEvent

__all__ = ["SNMP_TRAP_ADDRESS_OID", "relay", "relay_line"]

SNMP_TRAP_ADDRESS_OID = "1.3.6.1.6.3.18.1.3.0"


def relay(item: TrapEvent, policy: snmpconf.SnmpPolicy) -> TrapEvent:
    """``item`` as the device it relays, when its source is a trusted forwarder; else unchanged."""
    if not policy.forwarders:
        return item
    named = _named(item)
    if named is None or named == item.device or not _trusted(item.device, policy):
        return item
    return item.model_copy(update={"device": named})


def relay_line(line: SyslogLine, policy: snmpconf.SnmpPolicy) -> SyslogLine:
    """A syslog line as the device it relays (ADR #606): from a trusted forwarder — a central
    rsyslog — the host the line names is the device, when it is an address."""
    if not policy.forwarders or not line.host or not _trusted(line.device, policy):
        return line
    try:
        named = str(ipaddress.ip_address(line.host))
    except ValueError:
        return line
    return line.model_copy(update={"device": named})


def _trusted(source: str, policy: snmpconf.SnmpPolicy) -> bool:
    try:
        address = ipaddress.ip_address(source)
    except ValueError:
        return False
    return any(address in net for net in snmpconf.forwarder_networks(policy))


def _named(item: TrapEvent) -> str | None:
    """The last snmpTrapAddress.0 a forwarder appended, if it is a usable unicast address."""
    for varbind in reversed(item.varbinds):
        if varbind.oid != SNMP_TRAP_ADDRESS_OID:
            continue
        try:
            address = ipaddress.ip_address(varbind.value.strip())
        except ValueError:
            return None
        if address.is_unspecified or address.is_multicast:
            return None
        return str(address)
    return None

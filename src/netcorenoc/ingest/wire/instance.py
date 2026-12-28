"""What names an alarm's instance in a trap: the interface, the table row, or the first value.

Split from `receiver.py` at the 400-line guard when the table rows arrived (ADR #543). The instance
is half an alarm's identity — the device, the event and the instance make one fault — so a wrong
one either merges two faults (one recovery clears both) or splits one (its clear finds nothing).
"""

from __future__ import annotations

from netcorenoc.ingest.vocabulary import known_oids, trappack
from netcorenoc.ingest.wire.events import Varbind

__all__ = ["MAX_INSTANCE_CHARS", "ROW_INDEXED_ENTRIES", "instance_of", "of_kind", "row_index"]

MAX_INSTANCE_CHARS = 120
_SKIP = (known_oids.SYS_UPTIME_OID, known_oids.SNMP_TRAP_OID)
#: What a forwarder appends (RFC 3584 §3.1): the agent's address, community and enterprise. Never
#: the instance while the trap carries anything of its own (ADR #546): a forwarded trap named its
#: device first, and every event of one class on that device became one alarm.
_FRAMING = ("1.3.6.1.6.3.18.1.3.0", "1.3.6.1.6.3.18.1.4.0", "1.3.6.1.6.3.1.1.4.3.0")
#: Tables whose rows a trap names by their **index**, never by a column's value (ADR #543). A BGP
#: session is its peer's address and an OSPF adjacency its neighbour's: the value of
#: `bgpPeerState` (idle, 1) or `bgpPeerLastError` is the same for every session, and as the
#: instance it made three sessions one alarm, which the first session's recovery cleared while two
#: stayed down. The instance is the OID's suffix after the entry and its column.
ROW_INDEXED_ENTRIES = (
    "1.3.6.1.2.1.15.3.1.",  # BGP4-MIB bgpPeerEntry (RFC 4273): the peer's address
    "1.3.6.1.4.1.9.9.187.1.2.5.1.",  # CISCO-BGP4-MIB cbgpPeer2Entry: address type, address
    "1.3.6.1.4.1.2636.5.1.1.2.1.1.1.",  # BGP4-V2-MIB-JUNIPER jnxBgpM2PeerEntry
    "1.3.6.1.2.1.14.10.1.",  # OSPF-MIB ospfNbrEntry (RFC 4750): address, addressless index
)


def row_index(oid: str) -> str | None:
    """The row ``oid`` names in a table of :data:`ROW_INDEXED_ENTRIES`: its index, ``None`` for
    any other OID (or an entry's OID with no index after its column)."""
    for entry in ROW_INDEXED_ENTRIES:
        if oid.startswith(entry):
            column, _, index = oid[len(entry) :].partition(".")
            return index if column.isdigit() and index else None
    return None


def of_kind(place: str, varbinds: list[Varbind]) -> str:
    """``place``, and the kind of fault when the trap is one that reports every kind (ADR #599).

    An IOS XR line card says loss of signal and signal degrade of one port with the same
    `ceAlarmAsserted`, told apart by the alarm's type alone: as one alarm, the first to clear
    cleared both.
    """
    kind = next((vb.value for vb in varbinds if vb.oid.startswith(trappack.KIND_COLUMNS)), "")
    said = f"{trappack.KIND_MARK}{kind[:20]}" if kind else ""
    return place[: MAX_INSTANCE_CHARS - len(said)] + said


def instance_of(varbinds: list[Varbind]) -> str:
    """Where the trap says the fault is (`_place`), and its kind when one trap reports all."""
    return of_kind(_place(varbinds), varbinds)


def _place(varbinds: list[Varbind]) -> str:
    """Instance heuristic: ifIndex when present, else the row of a table that names its rows by
    index (a BGP peer, an OSPF neighbour: `row_index`, ADR #543), else the first payload
    varbind value that is neither an X.733 severity word nor a scalar's number.

    A vendor that sends its severity first made its raise `major` and its clear `cleared`: two rows
    for one fault (v0.28.0, ADR #432). A scalar (`.0`) holds the device's one value, and a number
    there is a reading — MikroTik's `mtxrHlTemperature.0 = 810` made each temperature a new alarm
    that no trap clears (ADR #476); a scalar's text (an address) still identifies.
    """
    for vb in varbinds:
        if vb.oid.startswith(known_oids.IF_INDEX_PREFIX):
            return vb.value[:MAX_INSTANCE_CHARS]
    for vb in varbinds:
        if (row := row_index(vb.oid)) is not None:
            return row[:MAX_INSTANCE_CHARS]
    payload = [vb for vb in varbinds if vb.oid not in _SKIP]
    payload = [vb for vb in payload if vb.oid not in _FRAMING] or payload
    payload = [vb for vb in payload if not (vb.oid[-2:] == ".0" and vb.value.lstrip("-").isdigit())]
    for vb in payload:
        if known_oids.severity_rank(vb.value) is None:
            return vb.value[:MAX_INSTANCE_CHARS]
    return payload[0].value[:MAX_INSTANCE_CHARS] if payload else ""

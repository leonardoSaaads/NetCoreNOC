"""What an SNMP message is made of: the objects asked for, written, and an answer, read (ADR #612).

BER, the little that asking needs, over `ber.py`, which reads lengths safely. Pure, and the standard
library alone: the proxy carries it too. Who is asked, and what is made of the answer, is
`snmpread.py`'s.
"""

from __future__ import annotations

from dataclasses import dataclass

from netcorenoc.ingest.wire import ber

__all__ = [
    "REPORT",
    "RESPONSE",
    "Answer",
    "Value",
    "arcs_of",
    "name_of",
    "read_answer",
    "tlv",
    "whole",
]

#: An object's value: a number, the octets as they came, or the text of an identifier or address.
Value = int | bytes | str

RESPONSE, REPORT = 0xA2, 0xA8
_NUMBERS = frozenset({0x02, 0x41, 0x42, 0x43, 0x46, 0x47})  # INTEGER, Counter, Gauge, TimeTicks…
_ADDRESS = 0x40
_NOTHING = frozenset({0x05, 0x80, 0x81, 0x82})  # NULL, noSuchObject, noSuchInstance, endOfMibView


def tlv(tag: int, *content: bytes) -> bytes:
    """One element: its tag, its length and what is in it."""
    body = b"".join(content)
    size = len(body)
    if size < 0x80:
        return bytes((tag, size)) + body
    long = size.to_bytes((size.bit_length() + 7) // 8, "big")
    return bytes((tag, 0x80 | len(long))) + long + body


def whole(value: int) -> bytes:
    return tlv(0x02, value.to_bytes(value.bit_length() // 8 + 1, "big", signed=True))


def arcs_of(oid: str) -> tuple[int, ...]:
    return tuple(int(arc) for arc in oid.split("."))


def name_of(oid: str) -> bytes:
    arcs = arcs_of(oid)
    out = bytearray()
    for arc in (arcs[0] * 40 + arcs[1], *arcs[2:]):
        groups = [arc & 0x7F]
        while arc := arc >> 7:
            groups.append(arc & 0x7F | 0x80)
        out += bytes(reversed(groups))
    return tlv(0x06, bytes(out))


def _text(content: bytes) -> str:
    arcs, value = [], 0
    for octet in content:
        value = value << 7 | octet & 0x7F
        if not octet & 0x80:
            arcs.append(value)
            value = 0
    if not arcs:
        raise ber.BerError("empty object identifier")
    first = min(arcs[0] // 40, 2)
    return ".".join(map(str, (first, arcs[0] - first * 40, *arcs[1:])))


def _value(data: bytes, element: ber.Tlv) -> Value | None:
    """What an object holds; None for one the device does not have."""
    if element.tag in _NOTHING:
        return None
    content = data[element.start : element.end]
    if element.tag in _NUMBERS:
        # A Counter64 may come in nine octets, the first of them zero.
        return int.from_bytes(content, "big", signed=element.tag == 0x02)
    if element.tag == 0x06:
        return _text(content)
    return ".".join(map(str, content)) if element.tag == _ADDRESS and len(content) == 4 else content


@dataclass(frozen=True)
class Answer:
    tag: int
    request: int
    status: int
    index: int
    binds: tuple[tuple[str, Value | None], ...]


def read_answer(data: bytes, at: int) -> Answer:
    pdu = ber.tlv(data, at)
    if pdu.tag not in (RESPONSE, REPORT):
        raise ber.BerError("not an answer")
    request = ber.tlv(data, pdu.start, 0x02)
    status = ber.tlv(data, request.end, 0x02)
    index = ber.tlv(data, status.end, 0x02)
    listed = ber.tlv(data, index.end, 0x30)
    binds, i = [], listed.start
    while i < listed.end:
        bind = ber.tlv(data, i, 0x30)
        name = ber.tlv(data, bind.start, 0x06)
        value = ber.tlv(data, name.end)
        binds.append((_text(data[name.start : name.end]), _value(data, value)))
        i = bind.end
    number, error, place = (ber.integer(data, element) for element in (request, status, index))
    return Answer(pdu.tag, number, error, place, tuple(binds))

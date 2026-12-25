"""A raw trap record: what is written to a spool the moment a datagram is admitted (ADR #450).

Split from `records.py` (ADR #512) so the standalone proxy (`netcorenoc/proxy/`) can write the
same record with the Python standard library alone — `records.py` also decodes events, which needs
the SNMP stack the proxy does not carry::

    b"R" | arrival (float64) | address length (4|16) | source port (uint16) | address | datagram
"""

from __future__ import annotations

import socket
import struct

__all__ = ["RAW", "raw"]

#: After the ``R``: arrival time, address length, source port.
RAW = struct.Struct("<dBH")


def raw(source: str, port: int, ts: float, datagram: bytes) -> bytes:
    """A datagram as a spool keeps it. ``source`` is an IPv4 or IPv6 address."""
    family = socket.AF_INET6 if ":" in source else socket.AF_INET
    address = socket.inet_pton(family, source)
    return b"R" + RAW.pack(ts, len(address), port) + address + datagram

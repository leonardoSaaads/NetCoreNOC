"""Who is wired to whom, from what each device says of its neighbours (LLDP, ADR #608).

Three facts shape this module, each learned from equipment and not from the standard:

* **The local port number is not the ifIndex** on many devices (Huawei numbers its ports apart), so
  a local port is found by its description and its identifier among the interfaces first.
* **The neighbour names its port as it likes**: `Gi0/1`, `GigabitEthernet0/1`, a MAC address, or a
  bare number that means something to it alone. When that neighbour was read too, its own list of
  interfaces settles which port it is; both ends then describe one cable, and it is one.
* **A neighbour is found by its management address**, then by the chassis it says it is, then by
  its name — and only when exactly one element answers to it. A guess would put a customer's
  circuit on a cable that does not exist.

Pure: what `snmpread` brought in, cables out.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from netcorenoc.ingest.wire.snmpread import Value

__all__ = ["ROOTS", "Cable", "Device", "Neighbour", "cables", "read"]

Values = Mapping[str, Value]

_REM, _REM_ADDR = "1.0.8802.1.1.2.1.4.1.1.", "1.0.8802.1.1.2.1.4.2.1.3."
_LOCAL, _LOC_PORT = "1.0.8802.1.1.2.1.3.", "1.0.8802.1.1.2.1.3.7.1."
#: LLDP-V2-MIB (IEEE 802.1AB-2009): the same table, one column on, its local port an ifIndex.
_REM2, _REM2_ADDR = "1.3.111.2.802.1.1.13.1.4.1.1.", "1.3.111.2.802.1.1.13.1.4.2.1.3."
_SYS_NAME = "1.3.6.1.2.1.1.5."
_IF_NAME, _IF_DESCR = "1.3.6.1.2.1.31.1.1.1.1.", "1.3.6.1.2.1.2.2.1.2."
_IF_ALIAS, _IF_MAC = "1.3.6.1.2.1.31.1.1.1.18.", "1.3.6.1.2.1.2.2.1.6."
#: What is read of a device: its neighbours, then what gives a port its name.
ROOTS = tuple(
    root.rstrip(".")
    for root in (_REM, _REM_ADDR, _REM2, _REM2_ADDR, _LOCAL, _SYS_NAME, _IF_NAME, _IF_DESCR,
                 _IF_ALIAS, _IF_MAC)
)  # fmt: skip
_CHASSIS_MAC, _CHASSIS_ADDRESS = 4, 5
_PORT_MAC, _PORT_NAMED = 3, (5, 7)  # interfaceName, local


@dataclass(frozen=True)
class Neighbour:
    """What a device says is at the other end of one of its ports."""

    port: str  # the device's own port: its name, and its ifIndex when it was found
    index: int | None
    addresses: tuple[str, ...]
    chassis: str
    name: str
    said: tuple[str, ...]  # what the neighbour calls its port, the likeliest first


@dataclass(frozen=True)
class Device:
    chassis: str = ""
    name: str = ""
    neighbours: tuple[Neighbour, ...] = ()
    names: Mapping[int, str] = field(default_factory=dict)  # ifIndex → the port's name
    known: Mapping[str, int] = field(default_factory=dict)  # every way to say a port → ifIndex

    def port(self, *said: str) -> tuple[str, int | None]:
        """The first of the ways it was said that is a port of this device; else as it was said."""
        for text in said:
            index = self.known.get(text.casefold())
            if index is not None:
                return self.names.get(index) or text, index
        return next((text for text in said if text), ""), None


@dataclass(frozen=True, order=True)
class Cable:
    """One cable: the lower element first, so that either end describes the same one."""

    a: int
    a_port: str
    a_index: int | None
    z: int
    z_port: str
    z_index: int | None


def _text(value: bytes | int | str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        value = value.decode("utf-8", "replace")
    return re.sub(r"[\x00-\x20\x7f]+", " ", str(value)).strip()[:120]


def _mac(value: bytes | int | str | None) -> str:
    raw = value if isinstance(value, bytes) else b""
    return raw.hex(":") if len(raw) == 6 else ""


def _under(values: Values, root: str) -> dict[str, bytes | int | str]:
    return {oid[len(root) :]: value for oid, value in values.items() if oid.startswith(root)}


def _identity(subtype: int, value: bytes | int | str | None) -> str:
    """A chassis or port identifier as text: a MAC as a MAC, an address as an address."""
    if isinstance(value, bytes) and subtype == _CHASSIS_ADDRESS and value[:1] in (b"\x01", b"\x02"):
        try:
            return str(ipaddress.ip_address(value[1:]))
        except ValueError:
            return ""
    return _mac(value) or _text(value)


def _address(index: list[int]) -> str:
    """The management address in the index of its table: its family, a length some agents leave
    out, its octets."""
    if not index or index[0] not in (1, 2):
        return ""
    size, octets = (4 if index[0] == 1 else 16), index[1:]
    if len(octets) == size + 1 and octets[0] == size:
        octets = octets[1:]
    if len(octets) != size or not all(0 <= o <= 255 for o in octets):
        return ""
    address = ipaddress.ip_address(bytes(octets))
    # Some say they are managed at their own localhost, which here would be somebody else.
    return "" if address.is_unspecified or str(address) in ("127.0.0.1", "::1") else str(address)


def _interfaces(values: Values) -> tuple[dict[int, str], dict[str, int]]:
    """Each interface's name, and every way one is said. A way two interfaces share says neither."""
    names: dict[int, str] = {}
    known: dict[str, int] = {}
    for root in (_IF_NAME, _IF_DESCR, _IF_ALIAS, _IF_MAC):
        said: dict[str, set[int]] = {}
        for at, value in _under(values, root).items():
            text = _mac(value) if root == _IF_MAC else _text(value)
            if text and at.isdigit():
                said.setdefault(text.casefold(), set()).add(int(at))
                if root in (_IF_NAME, _IF_DESCR):
                    names.setdefault(int(at), text)
        for text, indexes in said.items():
            if len(indexes) == 1:
                known.setdefault(text, *indexes)
    return names, known


def _rows(values: Values) -> dict[str, tuple[int, dict[int, bytes | int | str], list[str]]]:
    """Each neighbour's row: the local port's number, its columns as LLDP-MIB numbers them, and
    its management addresses."""
    out: dict[str, tuple[int, dict[int, bytes | int | str], list[str]]] = {}
    for table, addresses, shift, keys in (
        (_REM, _REM_ADDR, 0, 3),  # timeMark, localPortNum, index
        (_REM2, _REM2_ADDR, 1, 4),  # timeMark, localIfIndex, destination MAC, index
    ):
        for oid, value in _under(values, table).items():
            column, _, key = oid.partition(".")
            parts = key.split(".")
            if len(parts) == keys and column.isdigit():
                row = out.setdefault(f"{shift}:{key}", (int(parts[1]), {}, []))
                row[1][int(column) - shift] = value
        for oid in _under(values, addresses):
            parts = oid.split(".")
            found = out.get(f"{shift}:{'.'.join(parts[:keys])}")
            address = _address([int(p) for p in parts[keys:]])
            if found and address:
                found[2].append(address)
        if out:
            break  # a device with both tables says the same in each
    return out


def read(values: Values) -> Device:
    """A device and its neighbours, from its walk."""
    names, known = _interfaces(values)
    ports = _under(values, _LOC_PORT)
    neighbours = []
    device = Device(names=names, known=known)
    newer = any(oid.startswith(_REM2) for oid in values)
    for number, columns, addresses in _rows(values).values():
        subtype = columns.get(4)
        chassis = _identity(int(subtype) if isinstance(subtype, int) else 0, columns.get(5))
        # Its own port: by its description and its identifier, then by the number itself.
        said = (_text(ports.get(f"4.{number}")), _port_id(ports.get(f"3.{number}")))
        port, index = device.port(*said)
        if index is None and (number in names and (newer or not any(said))):
            port, index = names[number], number
        kind, port_id = columns.get(6), columns.get(7)
        theirs = [_port_id(port_id), _text(columns.get(8))]
        if kind not in _PORT_NAMED or theirs[0].isdigit():
            theirs.reverse()
        neighbours.append(
            Neighbour(
                port or str(number),
                index,
                tuple(addresses),
                chassis,
                _text(columns.get(9)),
                tuple(t for t in theirs if t),
            )
        )
    kind = values.get(f"{_LOCAL}1.0")
    return Device(
        chassis=_identity(int(kind) if isinstance(kind, int) else 0, values.get(f"{_LOCAL}2.0")),
        name=_text(values.get(f"{_LOCAL}3.0")) or _text(values.get(f"{_SYS_NAME}0")),
        neighbours=tuple(sorted(neighbours, key=lambda n: (n.port, n.name, n.chassis))),
        names=names,
        known=known,
    )


def _port_id(value: bytes | int | str | None) -> str:
    return _mac(value) or _text(value)


def _alone(pairs: list[tuple[str, int]]) -> dict[str, int]:
    """Only what one element answers to."""
    out: dict[str, set[int]] = {}
    for key, ne_id in pairs:
        if key:
            out.setdefault(key.casefold(), set()).add(ne_id)
    return {key: min(ids) for key, ids in out.items() if len(ids) == 1}


def cables(
    devices: Mapping[int, Device],
    at: Callable[[int, str], int | None],
    named: Mapping[str, int] | None = None,
) -> tuple[set[Cable], list[tuple[int, Neighbour]]]:
    """Every cable the devices describe, and the neighbours that are no element here.

    ``at(ne_id, address)`` is the element with that address in ``ne_id``'s network; ``named`` the
    elements by the name people gave them.
    """
    chassis = _alone([(d.chassis, ne_id) for ne_id, d in devices.items()])
    names = _alone([(d.name, ne_id) for ne_id, d in devices.items()])
    out: dict[tuple[int, str, int, str], Cable] = {}
    strangers = []
    for ne_id, device in devices.items():
        for seen in device.neighbours:
            found = [at(ne_id, address) for address in seen.addresses]
            found += [chassis.get(seen.chassis.casefold())]
            for book in (names, named or {}):
                found += [book.get(seen.name.casefold())]
            other = next((n for n in found if n is not None and n != ne_id), None)
            if other is None:
                if ne_id not in found:  # a port that hears its own device is a loop, not a cable
                    strangers.append((ne_id, seen))
                continue
            far = devices.get(other)
            port, index = far.port(*seen.said) if far else ((*seen.said, "")[0], None)
            ends = sorted(
                [(ne_id, seen.port, seen.index), (other, port, index)], key=lambda e: e[0]
            )
            (a, a_port, a_index), (z, z_port, z_index) = ends
            key = (a, a_port, z, z_port)
            had = out.get(key)
            if had is not None:  # the other end said it too: keep whichever index was found
                a_index = a_index if a_index is not None else had.a_index
                z_index = z_index if z_index is not None else had.z_index
            out[key] = Cable(a, a_port, a_index, z, z_port, z_index)
    return set(out.values()), strangers

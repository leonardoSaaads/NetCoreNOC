"""A device's SNMP agent for tests: GET, GETNEXT and GETBULK over a table of values, v1 or v2c.

Real datagrams, answered as a device answers them — the end of a table included, which SNMPv1 says
with an error and SNMPv2c with a value — so a walk is tested against the protocol and not against
a stand-in of the client. `lldp` writes the tables of a device and its neighbours.
"""

from __future__ import annotations

import asyncio
import ipaddress
from bisect import bisect_right
from collections.abc import Mapping, Sequence
from typing import Any

from pyasn1.codec.ber import decoder, encoder
from pysnmp.proto import api

Oid = tuple[int, ...]
Value = int | str | bytes | Oid

IF_NAME, IF_DESCR = "1.3.6.1.2.1.31.1.1.1.1", "1.3.6.1.2.1.2.2.1.2"
LLDP = "1.0.8802.1.1.2.1"


def _oid(text: str) -> Oid:
    return tuple(int(part) for part in text.strip(".").split("."))


class Agent(asyncio.DatagramProtocol):
    def __init__(self, values: Mapping[str, Value], community: str) -> None:
        self.values = {_oid(oid): value for oid, value in values.items()}
        self.order = sorted(self.values)
        self.community = community
        self.asked = 0
        self.transport: Any = None

    def connection_made(self, transport: Any) -> None:
        self.transport = transport

    def _next(self, after: Oid) -> Oid | None:
        at = bisect_right(self.order, after)
        return self.order[at] if at < len(self.order) else None

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        version = int(api.decodeMessageVersion(data))
        p = api.PROTOCOL_MODULES[version]
        message, _rest = decoder.decode(data, asn1Spec=p.Message())
        if str(p.apiMessage.get_community(message)) != self.community:
            return
        self.asked += 1
        request = p.apiMessage.get_pdu(message)
        response = p.apiMessage.get_response(message)
        pdu = p.apiMessage.get_pdu(response)
        asked = [tuple(oid) for oid, _value in p.apiPDU.get_varbinds(request)]
        times, binds = 1, []
        if version and request.isSameTypeWith(p.GetBulkRequestPDU()):
            times = int(p.apiBulkPDU.get_max_repetitions(request))
        for oid in asked:
            at: Oid | None = oid
            for _ in range(times):
                if not request.isSameTypeWith(p.GetRequestPDU()):
                    after = self._next(at) if at else None
                else:
                    after = oid if oid in self.values else None
                if after is None:
                    if version == 0:
                        p.apiPDU.set_varbinds(pdu, p.apiPDU.get_varbinds(request))
                        p.apiPDU.set_error_status(pdu, 2)
                        p.apiPDU.set_error_index(pdu, 1)
                        self.transport.sendto(encoder.encode(response), addr)
                        return
                    binds.append((at or oid, p.EndOfMibView()))
                    break
                value = self.values[after]
                kind = {int: p.Integer, tuple: p.ObjectIdentifier}.get(type(value), p.OctetString)
                if isinstance(value, int) and value >= 1 << 31:
                    kind = p.Counter64
                binds.append((after, kind(value)))
                at = after
        p.apiPDU.set_varbinds(pdu, binds)
        self.transport.sendto(encoder.encode(response), addr)


async def serve(
    address: str, values: Mapping[str, Value], community: str = "public", port: int = 0
) -> tuple[Agent, int]:
    """An agent at ``address``; its port."""
    transport, agent = await asyncio.get_running_loop().create_datagram_endpoint(
        lambda: Agent(values, community), local_addr=(address, port)
    )
    return agent, int(transport.get_extra_info("sockname")[1])


def says(agent: Agent, values: Mapping[str, Value]) -> None:
    """From now on the device answers this."""
    fresh = Agent(values, agent.community)
    agent.values, agent.order = fresh.values, fresh.order


def mac(text: str) -> bytes:
    return bytes.fromhex(text.replace(":", ""))


def lldp(
    name: str,
    chassis: str,
    ports: Mapping[int, str],
    neighbours: Sequence[Mapping[str, Any]] = (),
    *,
    numbers: Mapping[int, int] | None = None,
) -> dict[str, Value]:
    """A device's tables. ``ports``: ifIndex → name. ``numbers``: ifIndex → the number LLDP gives
    that port, when it is another. A neighbour: ``at`` (ifIndex), ``address``, ``chassis``,
    ``name``, ``port``, ``kind`` (its port's subtype; 5, the interface's name) and ``desc``."""
    numbered = {index: (numbers or {}).get(index, index) for index in ports}
    out: dict[str, Value] = {
        "1.3.6.1.2.1.1.5.0": name,
        f"{LLDP}.3.1.0": 4,
        f"{LLDP}.3.2.0": mac(chassis),
        f"{LLDP}.3.3.0": name,
    }
    for index, port in ports.items():
        out[f"{IF_DESCR}.{index}"] = out[f"{IF_NAME}.{index}"] = port
        out[f"{LLDP}.3.7.1.2.{numbered[index]}"] = 5
        out[f"{LLDP}.3.7.1.3.{numbered[index]}"] = port
        out[f"{LLDP}.3.7.1.4.{numbered[index]}"] = port
    for i, far in enumerate(neighbours, 1):
        key = f"0.{numbered[far['at']]}.{i}"
        row = f"{LLDP}.4.1.1"
        out[f"{row}.4.{key}"] = 4
        out[f"{row}.5.{key}"] = mac(far["chassis"])
        out[f"{row}.6.{key}"] = far.get("kind", 5)
        out[f"{row}.7.{key}"] = far.get("port", "")
        out[f"{row}.8.{key}"] = far.get("desc", "")
        out[f"{row}.9.{key}"] = far.get("name", "")
        if far.get("address"):
            octets = ".".join(str(b) for b in ipaddress.ip_address(far["address"]).packed)
            out[f"{LLDP}.4.2.1.3.{key}.1.4.{octets}"] = 2
    return out

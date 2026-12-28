"""Reading a device's tables over SNMP with the vault's credential (ADRs #454, #608).

GETNEXT and GETBULK alone, which change nothing on the device. A table is read from its root until
an object outside it, within a time and a number of objects: an agent that answers in circles, or
one with a hundred thousand interfaces, costs that much and no more.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Mapping, Sequence
from typing import Any

__all__ = ["MAX_OBJECTS", "SnmpError", "auth", "walk"]

#: Every object of one walk, all its tables together.
MAX_OBJECTS = 40_000
#: Objects asked for in one GETBULK: an answer of a kilobyte or two, that fits one datagram.
REPETITIONS = 20

_AUTH = {
    "MD5": "usmHMACMD5AuthProtocol",
    "SHA": "usmHMACSHAAuthProtocol",
    "SHA-224": "usmHMAC128SHA224AuthProtocol",
    "SHA-256": "usmHMAC192SHA256AuthProtocol",
    "SHA-384": "usmHMAC256SHA384AuthProtocol",
    "SHA-512": "usmHMAC384SHA512AuthProtocol",
}
_PRIV = {
    "none": "usmNoPrivProtocol",
    "DES": "usmDESPrivProtocol",
    "3DES": "usm3DESEDEPrivProtocol",
    "AES-128": "usmAesCfb128Protocol",
    "AES-192": "usmAesCfb192Protocol",
    "AES-256": "usmAesCfb256Protocol",
}


class SnmpError(Exception):
    """The device did not answer, or refused; the message says which."""


def auth(row: Mapping[str, Any], fields: Mapping[str, str]) -> Any:
    """What pysnmp signs in with, from an opened vault credential."""
    from pysnmp.hlapi.v3arch import asyncio as hlapi

    if row["kind"] == "snmp_v3":
        return hlapi.UsmUserData(
            fields["username"],
            authKey=fields.get("auth_key"),
            privKey=fields.get("priv_key") or None,
            authProtocol=getattr(hlapi, _AUTH[fields["auth_protocol"]]),
            privProtocol=getattr(hlapi, _PRIV[fields.get("priv_protocol") or "none"]),
        )
    return hlapi.CommunityData(
        fields["community"], mpModel=0 if row["protocol_version"] == "v1" else 1
    )


def _plain(value: Any) -> bytes | int | str:
    """An object's value as Python has it: a number, an OID's text, or the octets as they came."""
    with contextlib.suppress(TypeError, ValueError):
        if hasattr(value, "asOctets"):
            return bytes(value.asOctets())
        if not hasattr(value, "asTuple"):
            return int(value)
    return str(value)


async def walk(
    row: Mapping[str, Any],
    fields: Mapping[str, str],
    roots: Sequence[str],
    *,
    within: float = 60.0,
    timeout: float = 4.0,
) -> dict[str, bytes | int | str]:
    """Every object under each of ``roots``, by OID. A table the device does not have is empty."""
    from pysnmp.hlapi.v3arch import asyncio as hlapi

    found: dict[str, bytes | int | str] = {}
    engine = hlapi.SnmpEngine()
    try:
        async with asyncio.timeout(within):
            target = await hlapi.UdpTransportTarget.create(
                (str(row["host"]), int(row["port"])), timeout=timeout, retries=1
            )
            signed, context = auth(row, fields), hlapi.ContextData()
            for root in roots:
                start = hlapi.ObjectType(hlapi.ObjectIdentity(root))
                only = {"lexicographicMode": False, "lookupMib": False}
                answers = (
                    hlapi.walk_cmd(engine, signed, target, context, start, **only)
                    if row.get("protocol_version") == "v1"
                    else hlapi.bulk_walk_cmd(
                        engine, signed, target, context, 0, REPETITIONS, start, **only
                    )
                )
                async for error, status, _index, binds in answers:
                    if error:
                        raise SnmpError(f"no answer: {error}")
                    if status:
                        if int(status) == 2:  # noSuchName: SNMPv1's end of a table
                            break
                        raise SnmpError(f"error: {status}")
                    for oid, value in binds:
                        found[str(oid)] = _plain(value)
                    if len(found) > MAX_OBJECTS:
                        raise SnmpError(f"more than {MAX_OBJECTS} objects")
    except TimeoutError as exc:
        raise SnmpError(f"not read in {within:g} s") from exc
    except (OSError, ValueError) as exc:
        raise SnmpError(f"failed: {type(exc).__name__}") from exc
    finally:
        engine.close_dispatcher()
    return found

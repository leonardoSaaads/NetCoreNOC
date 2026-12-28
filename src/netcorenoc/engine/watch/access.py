"""What a broker signs in to its own devices with: SNMP and gNMI, to read (ADR #612).

**A broker has its own access, and the NOC has another.** A broker watches a network: it is given
what reads it, by the admin who answers for that network, on the broker's own page. The NOC works on
equipment: what it signs in with — a shell, a file server, an API — is in its vault, in the hands of
its custodians. Neither opens the other's. So nothing here can change a device, and what is written
here is never shown again, to anybody.

Pure: what a form sends, cleaned and described.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from netcorenoc.ingest.wire.usmcore import AUTH_PROTOCOLS, NONE, PRIV_PROTOCOLS

__all__ = ["KINDS", "SNMP", "AccessError", "Kind", "about", "clean", "clean_host", "describe"]


class AccessError(ValueError):
    """What is wrong with what was given, in words for the person who gave it."""


@dataclass(frozen=True)
class Kind:
    label: str
    port: int
    versions: tuple[str, ...]
    fields: tuple[str, ...]


SNMP = ("snmp_community", "snmp_v3")
KINDS: dict[str, Kind] = {
    "snmp_community": Kind("SNMPv1 / v2c", 161, ("v2c", "v1"), ("community",)),
    "snmp_v3": Kind(
        "SNMPv3",
        161,
        ("v3",),
        ("username", "auth_protocol", "auth_key", "priv_protocol", "priv_key"),
    ),
    "gnmi": Kind("gNMI", 57400, ("TLS", "TLS, unverified"), ("username", "password")),
}
#: RFC 3414 §11.2: a password shorter than eight characters makes no key worth having.
MIN_PASSPHRASE = 8
_MAX = 256
_NAMES = {
    "community": "The community",
    "username": "The user",
    "auth_key": "The authentication password",
    "priv_key": "The privacy password",
    "password": "The password",  # nosec B105 - a label
}


def clean_host(host: str) -> str:
    """One device's address, or the network whose devices it reads."""
    try:
        net = ipaddress.ip_network(host.strip(), strict=False)
    except ValueError:
        raise AccessError("Give an address, 10.0.0.1, or a network, 10.0.0.0/16") from None
    return str(net if net.num_addresses > 1 else net.network_address)


def _text(fields: Mapping[str, str], name: str, least: int = 1) -> str:
    value = str(fields.get(name) or "")
    value = value.strip() if name == "username" else value
    if len(value) < least:
        what = f"has at least {least} characters" if value else "is missing"
        raise AccessError(f"{_NAMES[name]} {what}")
    if len(value) > _MAX or any(c in value for c in "\x00\r\n"):
        raise AccessError(f"{_NAMES[name]} is one line of at most {_MAX} characters")
    return value


def clean(kind_id: str, version: str, fields: Mapping[str, str]) -> tuple[str, dict[str, str]]:
    """The version and the fields as they will be sealed, or what is wrong with them."""
    kind = KINDS.get(kind_id)
    if kind is None:
        raise AccessError(f"kind: one of {', '.join(KINDS)}")
    if extra := sorted(set(fields) - set(kind.fields)):
        raise AccessError(f"{extra[0]}: not a field of {kind.label}")
    version = version.strip() or kind.versions[0]
    if version not in kind.versions:
        raise AccessError(f"version: one of {', '.join(kind.versions)}")
    if kind_id == "snmp_community":
        return version, {"community": _text(fields, "community")}
    if kind_id == "gnmi":
        return version, {n: _text(fields, n) for n in kind.fields}
    auth, priv = (fields.get(n) or NONE for n in ("auth_protocol", "priv_protocol"))
    if auth not in (NONE, *AUTH_PROTOCOLS):
        raise AccessError(f"auth_protocol: one of {', '.join((NONE, *AUTH_PROTOCOLS))}")
    if priv not in (NONE, *PRIV_PROTOCOLS):
        raise AccessError(f"priv_protocol: one of {', '.join((NONE, *PRIV_PROTOCOLS))}")
    if priv != NONE and auth == NONE:
        raise AccessError("Privacy needs authentication as well")
    out = {"username": _text(fields, "username"), "auth_protocol": auth, "priv_protocol": priv}
    if len(out["username"].encode()) > 32:
        raise AccessError("The user has at most 32 characters")
    if auth != NONE:
        out["auth_key"] = _text(fields, "auth_key", MIN_PASSPHRASE)
    if priv != NONE:
        out["priv_key"] = _text(fields, "priv_key", MIN_PASSPHRASE)
    return version, out


def about(kind_id: str, fields: Mapping[str, str]) -> str:
    """What may be read of it on the page: who signs in and how, never with what."""
    if kind_id != "snmp_v3":
        return fields.get("username", "")
    said = [fields["username"], fields["auth_protocol"], fields["priv_protocol"]]
    return " · ".join(part for part in said if part != NONE)


def describe() -> dict[str, Any]:
    """The form: each kind, its port, its versions and the protocols it can use."""
    return {
        "kinds": [
            {"id": k, "label": v.label, "port": v.port, "versions": list(v.versions)}
            for k, v in KINDS.items()
        ],
        "auth": [*AUTH_PROTOCOLS, NONE],
        "priv": [*PRIV_PROTOCOLS, NONE],
        "min_passphrase": MIN_PASSPHRASE,
    }

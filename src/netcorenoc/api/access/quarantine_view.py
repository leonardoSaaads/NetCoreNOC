"""The refused datagrams as an operator triages them (ADR #516).

The quarantine was a list of hashes: true, and of no use to the person who has to make traps
arrive. Read as Zabbix reads its unsupported items — grouped, each reason in words with what to
do about it — the same rows answer the questions that matter: *who is sending what we refuse, why,
and since when?* Each reason the decoder writes (`ingest/receiver.py`, `ingest/usm.py`) has here its
label, a sentence of advice and the screen that fixes it; one this table does not know reads as
itself, so a new reason is never hidden.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

__all__ = ["REASONS", "describe", "summary"]

_SNMP = ("#/settings?tab=snmp", "SNMP settings")
#: reason code -> (label, what to do, (screen, its name) or None).
REASONS: dict[str, tuple[str, str, tuple[str, str] | None]] = {
    "community-not-accepted": (
        "Unknown community",
        "The device sends a community this appliance does not accept. Add it to the accepted "
        "communities, or correct the device's trap community.",
        _SNMP,
    ),
    "snmp-v1-not-accepted": (
        "SNMPv1 refused",
        "SNMPv1 is switched off. Switch it on, or configure the device to send v2c or v3.",
        _SNMP,
    ),
    "snmp-v2c-not-accepted": (
        "SNMPv2c refused",
        "SNMPv2c is switched off. Switch it on, or configure the device to send v3.",
        _SNMP,
    ),
    "snmp-v3-not-accepted": (
        "SNMPv3 refused",
        "SNMPv3 is switched off. Switch it on to accept this device's traps.",
        _SNMP,
    ),
    "v3-unknown-user": (
        "Unknown SNMPv3 user",
        "The device sends as a user this appliance does not know. Add the user with the device's "
        "authentication and privacy settings.",
        _SNMP,
    ),
    "v3-authentication-failed": (
        "SNMPv3 authentication failed",
        "The user exists but the authentication key or protocol differs from the device's. "
        "Compare the passphrase and the protocol (SHA, SHA-256…) on both sides.",
        _SNMP,
    ),
    "v3-decryption-failed": (
        "SNMPv3 decryption failed",
        "The privacy key or protocol (AES-128, AES-256…) differs from the device's.",
        _SNMP,
    ),
    "v3-not-in-time-window": (
        "SNMPv3 outside its time window",
        "The device's clock or engine boots disagree with what was seen before (replay "
        "protection). Check the device's clock; the window can be relaxed in SNMP settings.",
        _SNMP,
    ),
    "v3-unknown-engine-id": (
        "Unknown SNMPv3 engine",
        "The user is pinned to another engine ID. Correct the engine ID, or leave it empty.",
        _SNMP,
    ),
    "v3-security-level-too-low": (
        "SNMPv3 security level too low",
        "The device sends with less security than the user requires (noAuth, or no privacy).",
        _SNMP,
    ),
    "v3-unsupported-security-level": (
        "Unsupported SNMPv3 security level",
        "The message asks for a security level this appliance does not support.",
        None,
    ),
    "v3-privacy-unavailable": (
        "SNMPv3 privacy unavailable",
        "This appliance lacks the cipher the device uses. Choose AES on the device.",
        None,
    ),
    "v3-unsupported-security-model": (
        "Unsupported SNMPv3 security model",
        "Only the user-based security model (USM) is supported.",
        None,
    ),
    "v3-malformed": (
        "Malformed SNMPv3 message",
        "The message does not parse as SNMPv3. Often a device bug, or something that is not SNMP "
        "sent to the trap port.",
        None,
    ),
    "malformed-v1-message": (
        "Malformed SNMPv1 trap",
        "The trap does not parse. Check the device's firmware, or what else sends to this port.",
        None,
    ),
    "missing-trap-oid": (
        "No trap OID",
        "An SNMPv2c notification without snmpTrapOID — not a trap this appliance can classify.",
        None,
    ),
    "bad-trap-oid": (
        "Unreadable trap OID",
        "The trap's OID is not a valid object identifier.",
        None,
    ),
    "ber-decode-failed": (
        "Not SNMP",
        "The datagram is not an SNMP message at all: something other than a device's traps — a "
        "scanner, a syslog sender, a test — is sending to the trap port. Find the source and stop "
        "it.",
        None,
    ),
    "malformed-v2c-message": (
        "Malformed SNMPv2c trap",
        "An SNMPv2c message that does not parse: often a device bug. Check its firmware.",
        None,
    ),
    "unsupported-snmp-version": (
        "Unknown SNMP version",
        "The message claims an SNMP version this appliance does not know.",
        None,
    ),
    "decoder-failed": (
        "Could not be decoded",
        "The decoder failed on this datagram and kept only its hash; the log has the error.",
        None,
    ),
    "not-a-trap-pdu": (
        "Not a trap",
        "An SNMP message that is not a notification (a GET or a response) reached the trap port: "
        "a poller or a scanner is pointed at it.",
        None,
    ),
}


def describe(reason: str) -> dict[str, Any]:
    """A reason as the screen shows it; an unknown one reads as itself."""
    code = reason.split(":", 1)[0]
    if code.startswith("unsupported-snmp-version-"):
        code = "unsupported-snmp-version"
    label, advice, action = REASONS.get(code, (reason, "", None))
    return {
        "reason": code,
        "label": label,
        "advice": advice,
        "action": None if action is None else {"href": action[0], "label": action[1]},
    }


def summary(rows: Iterable[Mapping[str, Any]], hours: int) -> dict[str, Any]:
    """Groups of (source, reason) — ``count``, ``first_at``, ``last_at`` — as the screen reads
    them: the reasons with their advice, most frequent first, and the groups under them."""
    groups = [{**dict(r), **describe(str(r["reason"]))} for r in rows]
    reasons: dict[str, dict[str, Any]] = {}
    for g in groups:
        entry = reasons.setdefault(
            g["reason"],
            {k: g[k] for k in ("reason", "label", "advice", "action")} | {"count": 0, "sources": 0},
        )
        entry["count"] += int(g["count"])
        entry["sources"] += 1
    return {
        "hours": hours,
        "total": sum(int(g["count"]) for g in groups),
        "sources": len({g["source"] for g in groups}),
        "reasons": sorted(reasons.values(), key=lambda r: -r["count"]),
        "groups": sorted(groups, key=lambda g: (-int(g["count"]), str(g["source"]))),
    }

"""The alarms NetCoreNOC raises itself, under object identifiers of its own (ADR #605).

A device that is switched off sends no trap, and a syslog line has no OID. Both become an alarm
like any other — the same row, the same correlation, the same case — so each needs a class, and a
class is an OID. These are under ``2.25`` (ITU-T X.667): the arc where a UUID is an identifier
that needs no registration and that no vendor can also have. They never leave this appliance.

A fault's recovery is always the same OID with ``.0`` after it, so the two are a pair without a
table (`known_oids.clear_of`).
"""

from __future__ import annotations

__all__ = [
    "MESSAGE",
    "ROOT",
    "SEVERITY",
    "SILENT",
    "SILENT_SINCE",
    "SILENT_WITH",
    "SUBJECT",
    "SYSLOG",
    "VARBINDS",
    "clear_of",
    "fault_of",
    "is_own",
    "notifications",
]

ROOT = "2.25.146741862156645857632205644830904443752"
#: An element that stopped answering.
SILENT = f"{ROOT}.1"
#: What a syslog message says, one arc per event: ``.1`` for the shipped ones (`syslog.yaml`) and
#: ``.2`` for an admin's own.
SYSLOG = f"{ROOT}.2"

#: What these alarms carry, as a trap carries its varbinds.
SEVERITY, SILENT_SINCE, SILENT_WITH, MESSAGE, SUBJECT = (f"{ROOT}.0.{n}" for n in range(1, 6))
VARBINDS = {
    SEVERITY: "severity",
    SILENT_SINCE: "lastAnswer",
    SILENT_WITH: "silentTogetherWith",
    MESSAGE: "message",
    SUBJECT: "subject",
}


def is_own(oid: str) -> bool:
    return oid.startswith(f"{ROOT}.")


def clear_of(oid: str) -> str | None:
    """The recovery of one of these faults; None for a recovery, or for anybody else's OID."""
    return f"{oid}.0" if is_own(oid) and not oid.endswith(".0") else None


def fault_of(oid: str) -> str | None:
    return oid.removesuffix(".0") if is_own(oid) and oid.endswith(".0") else None


def notifications() -> list[tuple[str, str, str]]:
    """(OID, name, severity) of the ones that are always the same."""
    return [
        (SILENT, "Not answering", "critical"),
        (f"{SILENT}.0", "Answering again", "cleared"),
    ]

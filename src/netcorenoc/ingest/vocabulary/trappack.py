"""The built-in trap pack: vendors' own trap names, and a default severity (v0.24.0, ADR #400).

**Plug and play.** An appliance that has just been pointed at a network should already know that
`1.3.6.1.4.1.2011.5.25.219.2.2.3` is Huawei's `hwBoardFail`, and that a board failure is serious,
without an operator typing either. This module ships that knowledge:

* **the names are the vendors'** — every notification of a network vendor or a standard module,
  and every object those modules declare (the varbinds their traps carry), as declared in the
  vendor's own MIB module, resolved to its numeric OID by `tools/trappack_build.py` and shipped as
  `trappack.tsv.gz` and `trapobjects.tsv.gz`, with the module each came from;
* **the severity is a published default, not the vendor's word.** A MIB module almost never states
  a severity, so each notification NAME is graded by `grade()` below — a category table an
  operator can read: failures of power, boards and signal are critical; links, sessions, fans,
  temperature and optics are major; utilisation thresholds are minor; configuration, login and
  topology notices are warnings; recoveries are `cleared`. A name no category matches is left
  ungraded rather than guessed.

**It is the lowest rung of the catalogue.** An operator's declaration and an imported file both
outrank it (`store/class_rules.SOURCES`), so any default here is one gesture from corrected.

**What it costs.** Nothing per trap. The notifications are read once into a dict keyed by OID
(~15 000 entries); the catalogue resolves a class with one lookup and memoises the answer per OID,
so a class is resolved once per catalogue lifetime whatever the traffic. The objects are read only
when a varbind name is first asked for. There is no table, no migration and no query.
"""

from __future__ import annotations

import bisect
import gzip
import re
from dataclasses import dataclass
from functools import cache
from importlib import resources

from netcorenoc.ingest.vocabulary import own, syslogpack

#: The categories, in the order they are tried — the first that matches a notification's name
#: wins. Each is `(severity, pattern)`, matched case-insensitively against the name with its
#: camel-case split into words, so `hwBoardFail` is read as `hw board fail`.
CATEGORIES: tuple[tuple[str, str], ...] = (
    # A recovery is a statement that a fault is over — X.733's `cleared`. Matched on the name's
    # LAST word, so `hwPowerFailResume` is a recovery and `upsBatteryLow` is not.
    (
        "cleared",
        r"\b(resume|resumed|recover|recovered|recovery|restore|restored|clear|cleared|"
        r"normal|ok|up|online|insert|inserted|back|resolved|return|returned|established|"
        r"present|good|end|ended|disappear|disappeared|deassert|deasserted|clr|falling|"
        r"cancel|cancelled|finish|finished|succeed|succeeded|success|recover(ed)?)$",
    ),
    # Notices whose words would otherwise read as a fault: a refused login is an event, not a
    # failure of the equipment.
    (
        "warning",
        r"\b(auth|authentication|authen|login|logon|logout|logoff|password|user|"
        r"config|configuration|cfg|save|saved|commit|committed|topology change|new root|"
        r"license|licence|expire|expired|expiry|cold ?start|warm ?start)\b",
    ),
    (
        "critical",
        r"\b(dying ?gasp|power (fail|failure|off|lost|loss|invalid|down|abnormal|outage)|"
        r"(psu|power supply|pwr|power module) (fail|failure|removed?|abnormal|invalid|down)|"
        r"(board|card|lpu|mpu|sru|chassis|slot|linecard|line card|supervisor|sup|fpc|pic) "
        r"(fail|failure|failed|invalid|down|crash|removed?|pull ?out|offline)|"
        r"los|lof|loss of (signal|frame|light)|signal (lost|loss)|fiber (cut|break)|"
        r"(node|device|system|ne) (down|unreachable|offline|fail|failure|crash|halt))\b",
    ),
    (
        "major",
        r"\b(link ?down|port ?down|if ?down|interface ?down|down|fail|failure|failed|fault|"
        r"backward ?trans(ition)?|(neighbou?r|nbr|adjacency|peer|session) (down|loss|lost|fail)|"
        r"unreachable|offline|fan|temperature|temp|overheat|over ?temp|voltage|"
        r"optical|rx ?power|tx ?power|laser|removed?|pull ?out|invalid|abnormal|lost|loss|"
        r"degrade|degraded|exhaust|exhausted|full|overflow|crash|reboot|restart|reload|"
        r"switchover|failover|standby|battery|loop|storm|"
        r"ais|rdi|lom|lop|ber|sd|sf|tim|uneq|plm|bdi|oci|lck|defect|degradation)\b",
    ),
    (
        "minor",
        r"\b(threshold|rising|exceed|exceeded|over|overload|high|utili[sz]ation|usage|cpu|"
        r"memory|mem|storage|disk|congestion|drop|drops|discard|flap|flapping|error|errors|"
        r"crc|collision|mismatch|conflict|duplicate|low)\b",
    ),
    (
        "warning",
        r"\b(change|changed|changes|state|status|notify|notification|event|alarm|warning|"
        r"master|backup|elect|elected)\b",
    ),
)

_COMPILED = tuple((sev, re.compile(rx)) for sev, rx in CATEGORIES)
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|[_\-.]+")


def words(name: str) -> str:
    """`hwBoardFailResume` -> `hw board fail resume`; `LOSAlarm` -> `los alarm`."""
    return " ".join(w for w in _CAMEL.split(name) if w).lower()


#: Words a vendor appends to every notification name, which say nothing about which one it is:
#: `hwOnuLosResumeTrap` is a recovery, and read with `trap` last it would not be.
_FILLER = frozenset(
    {
        "trap",
        "traps",
        "notification",
        "notifications",
        "notif",
        "notify",
        "event",
        "alarm",
        "alarms",
        "ind",
        "info",
        "msg",
    }
)


def grade(name: str) -> str | None:
    """The default severity for a notification NAME, or None where no category applies."""
    parts = words(name).split()
    while len(parts) > 1 and parts[-1] in _FILLER:
        parts.pop()
    text = " ".join(parts)
    for severity, pattern in _COMPILED:
        if pattern.search(text):
            return severity
    return None


@dataclass(frozen=True)
class Entry:
    """One notification the pack knows: its name, the MIB module that declares it, the vendor, and
    the default severity (None where no category applies)."""

    oid: str
    name: str
    module: str
    vendor: str
    severity: str | None


@dataclass(frozen=True)
class Pack:
    notifications: dict[str, Entry]


def _read(name: str) -> list[list[str]]:
    try:
        raw = resources.files("netcorenoc.ingest.vocabulary").joinpath(name).read_bytes()
    except FileNotFoundError, OSError:
        return []
    return [line.split("\t") for line in gzip.decompress(raw).decode("utf-8").splitlines()]


@cache
def pack() -> Pack:
    """The shipped notifications, read once. An absent file is an empty pack, never an error."""
    notifications: dict[str, Entry] = {}
    for row in _read("trappack.tsv.gz"):
        oid, name, module, vendor, severity = (row + [""] * 5)[:5]
        notifications[oid] = Entry(oid, name, module, vendor, severity or None)
    # ADRs #605, #606: the ones it raises itself, and the ones it reads in syslog.
    for oid, name, severity in (*own.notifications(), *syslogpack.notifications()):
        notifications[oid] = Entry(oid, name, "NetCoreNOC", "", severity)
    return Pack(notifications)


@cache
def _objects() -> tuple[list[str], list[str]]:
    """Every object the pack names, as two parallel lists sorted by the OID's TEXT — read on the
    first varbind lookup and never on the ingest path. Two lists rather than a dict of ~116 000
    entries, and text keys rather than integer tuples: a varbind name is display text, looked up
    rarely, and an exact-match bisect needs only a consistent order, not a numeric one."""
    rows = sorted((row[0], row[1]) for row in _read("trapobjects.tsv.gz") if len(row) >= 2)
    return [r[0] for r in rows], [r[1] for r in rows]


def object_name(oid: str) -> str | None:
    """The name of a varbind OID: the object itself or, for a table cell, its column — found by
    dropping index arcs one at a time, never by a string prefix. `hwEntityCpuUsage.16842753` is
    `hwEntityCpuUsage`."""
    arcs = oid.strip(".").split(".")
    keys, names = _objects()
    for n in range(len(arcs), 6, -1):
        head = ".".join(arcs[:n])
        at = bisect.bisect_left(keys, head)
        if at < len(keys) and keys[at] == head:
            return names[at]
    return None


#: How a recovery's name becomes its fault's within one MIB module (ADR #475): `hwPortPhysicalUp` →
#: `hwPortPhysicalDown`, `cienaCesPortNotificationPortSignalDegradeClear` → `…Set`,
#: `hwOpticalInvalidResume` → `hwOpticalInvalid`, `hwIfControlFlapResume` → `…Suppress`. Each is a
#: `(recovery's last word, fault's last word)`; the first whose fault the module declares wins.
#: The BGP session's pair (ADR #543) is RFC 4273's `bgpEstablished…`/`bgpBackwardTrans…`, which
#: the vendors' BGP MIBs repeat — seen in the lab, a session coming back opened an alarm of its own.
#: From `Cleared`/`Raised` on they are ADR #597's: Cisco's `ceAlarmCleared`/`ceAlarmAsserted`,
#: Nokia's `…Cleared`/`…Raised`, Huawei's `…Deassert`, `…Resume`/`…Alarm`, `…Recover`/`…Fault`.
CLEAR_SWAPS: tuple[tuple[str, str], ...] = (
    ("Up", "Down"),
    ("Established", "BackwardTransition"),
    ("EstablishedNotification", "BackwardTransNotification"),
    ("EstablishedNotification", "BackwardTransitionNotification"),
    ("Clear", "Set"),
    ("Clear", "Raise"),
    ("Resume", "Rising"),
    ("Resume", "Suppress"),
    ("Clear", "RisingAlarm"),
    ("Clear", "Alarm"),
    ("Clear", ""),
    ("Cleared", ""),
    ("Resume", ""),
    ("Resumed", ""),
    ("Recover", ""),
    ("Recovered", ""),
    ("Restore", ""),
    ("Restored", ""),
    ("Deassert", "Assert"),
    ("Normal", "Abnormal"),
    ("Online", "Offline"),
    ("Insert", "Remove"),
    ("Inserted", "Removed"),
    ("Present", "Absent"),
    ("Clr", ""),
    ("Cleared", "Raised"),
    ("Cleared", "Asserted"),
    ("Clear", "Exceed"),
    ("Clr", "Alm"),
    ("Clr", "Set"),
    ("Deassert", ""),
    ("Resume", "Alarm"),
    ("Resume", "Fail"),
    ("Recover", "Fault"),
    ("Recover", "Fail"),
    ("Recover", "Alarm"),
    ("Restore", "Fault"),
    ("Recovery", ""),
    ("Normal", "Alarm"),
    ("Normal", ""),
    ("OK", "Failed"),
)

#: What some vendors end every notification's name with: `…RaisedNotif`, `…ClearedNotif` (ADR #597).
#: The words that say which is which stand before it.
_ENDING = re.compile(r"(?:Notification|Notif|Traps?)$")

#: Severity columns that carry a number, and what their MIB says each stands for (ADR #597). The
#: trap's own statement, as an X.733 word would be; a number the table does not have says nothing.
#: CISCO-ENTITY-ALARM-MIB `ceAlarmHistSeverity`: critical(1), major(2), minor(3), info(4).
SEVERITY_COLUMNS: dict[str, dict[str, str]] = {
    "1.3.6.1.4.1.9.9.138.1.3.3.1.5": {"1": "critical", "2": "major", "3": "minor"},
}

#: State columns whose protocol has **one** notification for a session lost and for its return, and
#: the values that say it is back (ADR #615). RFC 4750 sends `ospfNbrStateChange` when a neighbour
#: regresses and when it "progresses to a terminal state (e.g., 2-Way or Full)"; RFC 5643 repeats
#: it for OSPFv3; Cisco sends its own for every step of a BGP session. Any other value ends nothing.
_NEIGHBOUR = {"4": "cleared", "8": "cleared"}  # twoWay, full
_PEER = {"6": "cleared"}  # established
STATE_COLUMNS: dict[str, dict[str, str]] = {
    "1.3.6.1.2.1.14.10.1.6": _NEIGHBOUR,  # OSPF-MIB ospfNbrState
    "1.3.6.1.2.1.14.11.1.5": _NEIGHBOUR,  # OSPF-MIB ospfVirtNbrState
    "1.3.6.1.2.1.191.1.9.1.8": _NEIGHBOUR,  # OSPFV3-MIB ospfv3NbrState
    "1.3.6.1.2.1.191.1.11.1.8": _NEIGHBOUR,  # OSPFV3-MIB ospfv3VirtNbrState
    "1.3.6.1.2.1.15.3.1.2": _PEER,  # BGP4-MIB bgpPeerState
    "1.3.6.1.4.1.9.9.187.1.2.5.1.3": _PEER,  # CISCO-BGP4-MIB cbgpPeer2State
}
_SPELLED = {**SEVERITY_COLUMNS, **STATE_COLUMNS}


#: The column that says **which** fault a trap reports, where a MIB has one notification for all of
#: them (ADR #599), as a prefix. CISCO-ENTITY-ALARM-MIB `ceAlarmHistAlarmType`.
KIND_COLUMNS = ("1.3.6.1.4.1.9.9.138.1.3.3.1.4.",)
#: Between the place and that kind in an alarm's instance: `1040 type 34`.
KIND_MARK = " type "


def column_severity(oid: str, value: str) -> str | None:
    """The X.733 word for a numeric severity or state, when its column is one of the above."""
    column = next((c for c in _SPELLED if oid.startswith(f"{c}.")), None)
    return _SPELLED[column].get(value.strip()) if column else None


def _fault_name(recovery: str, names: dict[str, str]) -> str | None:
    """The name, among one module's, of the fault that ``recovery`` ends."""
    ending = _ENDING.search(recovery)
    forms = [(recovery, "")]
    if ending:
        forms.append((recovery[: ending.start()], ending[0]))
    for name, rest in forms:
        for tail, head in CLEAR_SWAPS:
            if len(name) > len(tail) and name.endswith(tail):
                fault = name[: -len(tail)] + head + rest
                if fault in names and fault != recovery:
                    return fault
    return None


@cache
def clear_pairs() -> dict[str, str]:
    """``{fault OID: recovery OID}``, read from the vendors' own names — the shipped half of what
    the appliance otherwise learns from two alternations on one port (ADR #475).

    Kept only when unambiguous: the recovery is graded `cleared` and the fault is not, both are
    declared by the same module, and no other recovery of that module names the same fault (Huawei's
    `hwCssLinkDown` has two, `hwCssLinkUp` and `hwCssLinkDownResume`: left to alternation). Measured
    on this pack: about 3 000 pairs, built once per process (~35 ms) on the first trap, as the
    pack itself is. `known_oids.clear_of` puts the standard ones first.
    """
    notifications = pack().notifications
    by_module: dict[str, dict[str, str]] = {}
    for entry in notifications.values():
        by_module.setdefault(entry.module, {})[entry.name] = entry.oid
    found: dict[str, list[str]] = {}
    for entry in notifications.values():
        if entry.severity != "cleared":
            continue
        names = by_module[entry.module]
        name = _fault_name(entry.name, names)
        if name is not None and notifications[names[name]].severity != "cleared":
            found.setdefault(names[name], []).append(entry.oid)
    return {fault: clears[0] for fault, clears in found.items() if len(clears) == 1}


@cache
def fault_pairs() -> dict[str, str]:
    """``{recovery OID: fault OID}`` — `clear_pairs` read the other way."""
    return {clear: fault for fault, clear in clear_pairs().items()}

"""What a value in a trap is for: the place, the kind of fault, its severity, or only the moment.

An alarm is a device, an event and a place, so reading a trap wrongly here merges two faults or
never ends one. The vendors' own MIBs say what each column is (ADR #620): `tools/trappack_build.py`
reads it from the objects their notifications list, and ships it as `trapcolumns.tsv.gz`:

* **place** — a slot, a PON port, an ONT, a service on it. An OLT says where in four of them;
* **name** — of a port or a module: a place by itself;
* **varies** — the time, a sequence number, an operational state. It differs between a fault and
  its recovery, so its value names nothing; the row it stands in does (`row`);
* **device** — its own serial or MAC address: every fault of the device has it;
* **severity** — a number the MIB gives an X.733 word: ADVA's `6` is *cleared*;
* **state** — whether the alarm is being raised or ended: Cisco ONS 15454's `20` is *cleared*.

What no MIB spells in a form a program can read is written below, each with where it comes from.

Read once, on the first trap; a lookup after that is a dictionary's. Pure.
"""

from __future__ import annotations

import gzip
from functools import cache, lru_cache
from importlib import resources

__all__ = [
    "KIND_COLUMNS",
    "KIND_MARK",
    "NAME",
    "PLACE",
    "is_over",
    "role",
    "row",
    "says_kind",
    "word",
]

PLACE, NAME, STATE = "place", "name", "state"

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
    # OLTs (ADR #620): the MIB says it in words, or the value is a state by another name.
    "1.3.6.1.4.1.13464.1.14.2.5.6.6": {"0": "cleared"},  # NGPON-MIB gponTrapStatus
    "1.3.6.1.4.1.3320.10.3.7.1": {"2": "cleared"},  # NMS-GPON-MIB gponOnuStatusChange: activated
    "1.3.6.1.4.1.3320.10.3.8.1": {"2": "cleared"},  # NMS-GPON-MIB gponOnuDyingGaspStatus: false
    "1.3.6.1.4.1.3320.10.3.6.1": {"3": "cleared"},  # …OnuSfpParameterAlarmStatus: normal
    "1.3.6.1.4.1.3320.10.2.5.1": {"3": "cleared"},  # …OltPonSfpParameterAlarmStatus: normal
}

#: The column that says **which** fault a trap reports, where a MIB has one notification for all of
#: them (ADR #599).
KIND_COLUMNS = (
    "1.3.6.1.4.1.9.9.138.1.3.3.1.4.",  # CISCO-ENTITY-ALARM-MIB ceAlarmHistAlarmType
    "1.3.6.1.4.1.34592.1.5.1.1.4.6.1.",  # CDATA-GPON-MIB gponTrapId
    "1.3.6.1.4.1.17409.2.2.12.1.2.4.",  # NSCRTV-FTTX-GPON-MIB gponTrapCode
    "1.3.6.1.4.1.17409.2.2.11.1.2.4.",  # NSCRTV-FTTX-EPON-MIB eponTrapCode
)
#: Between the place and that kind in an alarm's instance: `1040 type 34`.
KIND_MARK = " type "


@cache
def _shipped() -> dict[str, tuple[str, dict[str, str]]]:
    """`column -> (role, what its numbers stand for)`; empty, never an error, without its file."""
    try:
        raw = resources.files(__package__).joinpath("trapcolumns.tsv.gz").read_bytes()
    except FileNotFoundError, OSError:
        raw = gzip.compress(b"")
    found = {}
    for line in gzip.decompress(raw).decode("utf-8").splitlines():
        oid, role, values = line.split("\t")
        found[oid] = (role, dict(pair.split("=", 1) for pair in values.split()))
    found.update({oid: (STATE, values) for oid, values in STATE_COLUMNS.items()})
    return found


@lru_cache(maxsize=8192)
def _cell(oid: str) -> tuple[str | None, dict[str, str], str]:
    """`(role, its numbers, row)` of the cell ``oid``: whole arcs are dropped, one at a time, until
    what is left is a column the pack knows."""
    known, column = _shipped(), oid
    while column:
        if (found := known.get(column)) is not None:
            return *found, oid[len(column) + 1 :]
        column = column.rpartition(".")[0]
    return None, {}, ""


def role(oid: str) -> str | None:
    """What the value of ``oid`` is for, when its MIB says."""
    return _cell(oid)[0]


def row(oid: str) -> str:
    """The row of its table ``oid`` stands in; empty for a scalar, which has none."""
    index = _cell(oid)[2]
    return "" if index == "0" else index


def word(oid: str, value: str) -> str | None:
    """The X.733 word a number stands for in its column; None for a number the MIB does not name."""
    return _cell(oid)[1].get(value.strip())


def is_over(oid: str, value: str) -> bool:
    """A state column says the alarm is ended. It settles it: a Cisco ONS 15454 repeats in the
    clear the severity the alarm had."""
    return role(oid) == STATE and word(oid, value) == "cleared"


def says_kind(oid: str) -> bool:
    """Whether the value says which fault this is."""
    return oid.startswith(KIND_COLUMNS)

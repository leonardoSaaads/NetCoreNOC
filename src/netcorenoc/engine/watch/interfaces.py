"""A device's interfaces: which one a circuit's path means, and what is read of it (ADR #614).

IF-MIB (RFC 2863), which every device has. A circuit's sheet calls a port as people do — `1/3/2`,
`Te0/0/1`, `ge-0/0/1` — and the device calls it `TenGigabitEthernet0/0/1`. The port is the one with
that name; else the only one with that shelf, slot and port; else the one whose description
(`ifAlias`, where networks write what a port is for) names it. When two would do, none is chosen:
a wrong port would tell a customer that a circuit is well while it is down.

Pure.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from netcorenoc.ingest.wire.snmpread import Value

__all__ = ["NAMES", "Counts", "Interface", "asked", "find", "named", "read", "said"]

Values = Mapping[str, Value]

_ROW, _MORE = "1.3.6.1.2.1.2.2.1.", "1.3.6.1.2.1.31.1.1.1."
_DESCR, _NAME, _ALIAS = f"{_ROW}2.", f"{_MORE}1.", f"{_MORE}18."
#: What is walked to know the interfaces by name.
NAMES = tuple(root.rstrip(".") for root in (_NAME, _DESCR, _ALIAS))
_ADMIN, _OPER, _SPEED, _HIGH_SPEED = f"{_ROW}7.", f"{_ROW}8.", f"{_ROW}5.", f"{_MORE}15."
_IN, _OUT, _IN_32, _OUT_32 = f"{_MORE}6.", f"{_MORE}10.", f"{_ROW}10.", f"{_ROW}16."
_IN_ERRORS, _OUT_ERRORS = f"{_ROW}14.", f"{_ROW}20."
#: Read of each port at every turn. The 32-bit counters are for a device that has no others.
_ASKED = (_ADMIN, _OPER, _HIGH_SPEED, _SPEED, _IN, _OUT, _IN_32, _OUT_32, _IN_ERRORS, _OUT_ERRORS)

#: Shelf, slot and port at the end of a name: 1/3/2 of xe-1/3/2.
_PLACE = re.compile(r"\d+(?:[/.:-]\d+)+$")
_LETTERS = re.compile(r"^[a-z]+")
#: A description shorter than this names nothing.
_NAMING = 5
_UP, _DOWN = 1, frozenset((2, 6, 7))  # down, notPresent, lowerLayerDown


@dataclass(frozen=True)
class Interface:
    index: int
    name: str
    descr: str
    alias: str


def said(value: Value | None) -> str:
    """Text a device chose, on one line and cut to size."""
    text = value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value or "")
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())[:120]


def named(values: Values) -> list[Interface]:
    """Every interface a walk of :data:`NAMES` told of."""
    rows: dict[int, dict[str, str]] = {}
    for oid, value in values.items():
        for column in (_NAME, _DESCR, _ALIAS):
            if oid.startswith(column) and (index := oid[len(column) :]).isdigit():
                rows.setdefault(int(index), {})[column] = said(value)
    return [
        Interface(i, r.get(_NAME, ""), r.get(_DESCR, ""), r.get(_ALIAS, ""))
        for i, r in sorted(rows.items())
    ]


def _place(name: str) -> tuple[int, ...]:
    found = _PLACE.search(name)
    return tuple(int(n) for n in re.findall(r"\d+", found[0])) if found else ()


def _only(interfaces: Iterable[Interface], test: Callable[[Interface], bool]) -> Interface | None:
    found = [i for i in interfaces if test(i)]
    return found[0] if len(found) == 1 else None


def _short_for(short: str, name: str) -> bool:
    """`Te` is TenGigabitEthernet; nothing before the numbers says nothing."""
    one, other = (m[0] if (m := _LETTERS.match(n)) else "" for n in (short, name))
    return other.startswith(one) or one.startswith(other)


def find(port: str, interfaces: Iterable[Interface]) -> Interface | None:
    """The interface that ``port`` means, when exactly one does."""
    wanted, every = port.strip().casefold(), list(interfaces)
    if (own := wanted.removeprefix("ifindex.")) != wanted:
        if own.isdigit():
            return _only(every, lambda i: str(i.index) == own)
        wanted = own
    for i in every:
        if wanted in (i.name.casefold(), i.descr.casefold()):
            return i
    if place := _place(wanted):
        there = [i for i in every if place in (_place(i.name), _place(i.descr))]
        if len(there) > 1:
            there = [i for i in there if _short_for(wanted, (i.name or i.descr).casefold())]
        if there:
            return there[0] if len(there) == 1 else None
    if len(wanted) < _NAMING:
        return None
    word = re.compile(rf"(?<!\w){re.escape(wanted)}(?!\w)")
    return _only(every, lambda i: word.search(i.alias.casefold()) is not None)


# -- what is read of one, every minute ------------------------------------------------------------


@dataclass(frozen=True)
class Counts:
    """One port as a turn read it. ``state``: ``up``, ``down``, ``off`` (somebody switched it off)
    or empty, when the device did not say."""

    state: str
    speed_bps: float | None
    octets_in: int | None
    octets_out: int | None
    errors: int | None


def asked(index: int) -> list[str]:
    return [f"{column}{index}" for column in _ASKED]


def read(values: Values, index: int) -> Counts:
    def number(*columns: str) -> int | None:
        for column in columns:
            value = values.get(f"{column}{index}")
            if isinstance(value, int):
                return value
        return None

    admin, oper = number(_ADMIN), number(_OPER)
    if admin is not None and admin != _UP:
        state = "off"
    else:
        state = "up" if oper == _UP else "down" if oper in _DOWN else ""
    fast, slow = number(_HIGH_SPEED), number(_SPEED)
    bad = [n for n in (number(_IN_ERRORS), number(_OUT_ERRORS)) if n is not None]
    return Counts(
        state,
        fast * 1e6 if fast else float(slow) if slow else None,
        number(_IN, _IN_32),
        number(_OUT, _OUT_32),
        sum(bad) if bad else None,
    )

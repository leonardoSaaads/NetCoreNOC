"""Where each vendor keeps the light a port receives and sends (ADR #614).

There is no standard for it. Some tables have a row per interface; others have one per sensor or
module, called by a name that says which port it is of. Both are data here, one line a vendor, and
the objects of each port are looked for when the port is, once every few hours: every minute only
those two objects are read.

The objects and their units are those of the vendors' own MIBs, as LibreNMS reads them too:
JUNIPER-DOM-MIB, TIMETRA-PORT-MIB, HH3C-TRANSCEIVER-INFO-MIB, HUAWEI-ENTITY-EXTENT-MIB,
MIKROTIK-MIB, CISCO-ENTITY-SENSOR-MIB, and ENTITY-SENSOR-MIB (RFC 3433) for whoever follows it.
Pure.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from netcorenoc.engine.watch.interfaces import Interface, said
from netcorenoc.ingest.wire.snmpread import Value

__all__ = ["DARK_DBM", "SYS_OBJECT_ID", "look", "objects", "power", "roots"]

Values = Mapping[str, Value]

SYS_OBJECT_ID = "1.3.6.1.2.1.1.2.0"
_VENDORS = "1.3.6.1.4.1."
_ENTITY_NAME, _ENTITY_DESCR = "1.3.6.1.2.1.47.1.1.1.1.7.", "1.3.6.1.2.1.47.1.1.1.1.2."


@dataclass(frozen=True)
class _Rows:
    """A table with a row per port: by interface number (``{}``), or by a name in ``named``."""

    rx: str
    tx: str
    scale: float  # what one is, in dBm (or in microwatts)
    microwatts: bool = False
    named: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Sensors:
    """A row per sensor, its name in ENTITY-MIB: type, scale, precision and value columns."""

    table: str


_ROWS: dict[int, _Rows] = {
    2636: _Rows("1.3.6.1.4.1.2636.3.60.1.1.1.1.5.{}", "1.3.6.1.4.1.2636.3.60.1.1.1.1.7.{}", 0.01),
    6527: _Rows("1.3.6.1.4.1.6527.3.1.2.2.4.31.1.21.1.{}",
                "1.3.6.1.4.1.6527.3.1.2.2.4.31.1.16.1.{}", 0.1, microwatts=True),
    25506: _Rows("1.3.6.1.4.1.25506.2.70.1.1.1.12.{}", "1.3.6.1.4.1.25506.2.70.1.1.1.9.{}", 0.01),
    2011: _Rows("1.3.6.1.4.1.2011.5.25.31.1.1.3.1.8.{}", "1.3.6.1.4.1.2011.5.25.31.1.1.3.1.9.{}",
                0.01, named=(_ENTITY_NAME,)),
    14988: _Rows("1.3.6.1.4.1.14988.1.1.19.1.1.10.{}", "1.3.6.1.4.1.14988.1.1.19.1.1.9.{}",
                 0.001, named=("1.3.6.1.4.1.14988.1.1.19.1.1.2.",)),
}  # fmt: skip
_CISCO, _STANDARD = _Sensors("1.3.6.1.4.1.9.9.91.1.1.1.1."), _Sensors("1.3.6.1.2.1.99.1.1.1.")
_WATTS, _DBM, _UNITS = 6, 14, 9
_RECEIVES = re.compile(r"\b(rx|receiv\w*|input)\b", re.IGNORECASE)
_SENDS = re.compile(r"\b(tx|transmi\w*|output)\b", re.IGNORECASE)
#: A module that receives nothing says so with a number as low as it likes: this is no light.
DARK_DBM = -40.0


def _table(values: Values) -> _Rows | _Sensors:
    maker = str(values.get(SYS_OBJECT_ID, "")).removeprefix(_VENDORS).partition(".")[0]
    number = int(maker) if maker.isdigit() else 0
    return _ROWS.get(number) or (_CISCO if number == 9 else _STANDARD)


def roots(values: Values) -> tuple[str, ...]:
    """What else to walk to know the objects of this device's ports; nothing when they follow from
    the interface's number."""
    table = _table(values)
    if isinstance(table, _Rows):
        return tuple(root.rstrip(".") for root in table.named)
    kinds = (f"{table.table}{column}" for column in (1, 2, 3))
    return (*(root.rstrip(".") for root in (_ENTITY_NAME, _ENTITY_DESCR)), *kinds)


def _names(port: Interface) -> list[re.Pattern[str]]:
    """The port's names as they are found inside a longer one, `1/1` never inside `1/10`."""
    every = {n for n in (port.name, port.descr) if n}
    return [re.compile(rf"(?<![\w/.]){re.escape(n)}(?![\w/.])", re.IGNORECASE) for n in every]


def objects(values: Values, port: Interface) -> dict[str, Any]:
    """Where this port's power is: ``rx`` and ``tx``, each ``[object, scale, in watts]``."""
    table = _table(values)
    names = _names(port)
    if isinstance(table, _Rows):
        row: str | None = str(port.index)
        if table.named:
            row = _row(values, table.named, names)
        if row is None:
            return {}
        unit = [table.scale * 1e-6, True] if table.microwatts else [table.scale, False]
        return {"rx": [table.rx.format(row), *unit], "tx": [table.tx.format(row), *unit]}
    out: dict[str, Any] = {}
    kinds = f"{table.table}1."
    for oid, kind in values.items():
        if not oid.startswith(kinds) or kind not in (_WATTS, _DBM):
            continue
        row = oid[len(kinds) :]
        called = [said(values.get(f"{column}{row}")) for column in (_ENTITY_NAME, _ENTITY_DESCR)]
        if not any(name.search(text) for name in names for text in called):
            continue
        for way, words in (("rx", _RECEIVES), ("tx", _SENDS)):
            if way not in out and any(words.search(text) for text in called):
                scale, precision = (values.get(f"{table.table}{c}.{row}") for c in (2, 3))
                power = 3 * ((scale if isinstance(scale, int) else _UNITS) - _UNITS)
                power -= precision if isinstance(precision, int) else 0
                if abs(power) <= 30:
                    out[way] = [f"{table.table}4.{row}", 10.0**power, kind == _WATTS]
    return out


def _row(values: Values, columns: tuple[str, ...], names: list[re.Pattern[str]]) -> str | None:
    """The row whose name is the port's own, not one that only speaks of it."""
    for column in columns:
        for oid, value in values.items():
            if oid.startswith(column) and any(name.fullmatch(said(value)) for name in names):
                return oid[len(column) :]
    return None


def look(found: Mapping[str, Any]) -> list[str]:
    """The objects to read at each turn."""
    return [str(found[way][0]) for way in ("rx", "tx") if way in found]


def power(values: Values, found: Mapping[str, Any], way: str) -> float | None:
    """What was read, in dBm; None when nothing was; ``DARK_DBM`` when there is no light."""
    if way not in found:
        return None
    oid, scale, watts = found[way]
    value = values.get(str(oid))
    if not isinstance(value, int):
        return None
    amount = value * float(scale)
    if watts:
        amount = 10 * math.log10(amount * 1e3) if amount > 0 else -math.inf
    return round(max(amount, DARK_DBM), 2) if amount < 40 else None

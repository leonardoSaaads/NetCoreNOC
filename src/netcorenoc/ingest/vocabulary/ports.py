"""Where on an element an alarm is, in the words a command takes (ADR #598).

A trap names its interface as the equipment does (`Optics0/0/0/1`, `ether5`) and its instance is
often that interface's ifIndex. A person at the command line needs all three of them: `show
interface Optics0/0/0/1`, `show controllers optics 0/0/0/1`, and `…ifOperStatus.40` over SNMP.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from typing import Any

from netcorenoc.ingest.vocabulary import known_oids
from netcorenoc.ingest.vocabulary.trappack import KIND_MARK

#: The kind of interface before its place: `HundredGigE`, `xe-`, Huawei's `25GE`.
_KIND = re.compile(r"\d*[A-Za-z][A-Za-z_ -]*(?=\d)")
#: The columns that name an interface, the one people type first: ifName, ifDescr.
NAMED = ("1.3.6.1.2.1.31.1.1.1.1.", "1.3.6.1.2.1.2.2.1.2.")


def position(interface: str) -> str:
    """The place alone: `0/0/0/1` for `Optics0/0/0/1`; the name itself when it is only a place
    (`1/2/L1`) or has none."""
    kind = _KIND.match(interface)
    return interface[kind.end() :] if kind else interface


def same(one: str, other: str) -> bool:
    """Whether two names are one interface's: `Gi0/1` and `GigabitEthernet0/1`, as one device writes
    it in its log and in its table. The place is the same, and one kind is short for the other."""
    one, other = one.strip().casefold(), other.strip().casefold()
    if one == other:
        return bool(one)
    place = position(one)
    short, long = sorted((one[: -len(place)], other[: -len(place)]), key=len) if place else ("", "")
    return len(short) > 1 and position(other) == place and long.startswith(short)


def _row(alarm: Mapping[str, Any]) -> tuple[str, str] | None:
    """The interface row the trap names: its index and its name, `ifName` before `ifDescr`."""
    varbinds = alarm.get("varbinds")
    if isinstance(varbinds, str):
        try:
            varbinds = json.loads(varbinds)
        except ValueError:
            return None
    found = [vb for vb in varbinds or [] if isinstance(vb, dict) and vb.get("value")]
    for prefix in NAMED:
        for vb in found:
            if str(vb.get("oid")).startswith(prefix):
                return str(vb["oid"])[len(prefix) :], str(vb["value"])[:64]
    return None


def of(alarms: Iterable[Mapping[str, Any]]) -> dict[str, str | None]:
    """`interface`, `port` and `index` of the first alarm that says each of them. Every alarm is
    of one element, the one the case is about first; ``varbinds`` is what its trap carried."""
    index = None
    for alarm in alarms:
        instance = str(alarm.get("instance") or "").partition(KIND_MARK)[0]
        if name := known_oids.port_name(instance, alarm.get("varbinds")):
            return {"interface": name, "port": position(name), "index": instance}
        if row := _row(alarm):  # its instance is the name itself, or a part learned from traffic
            # No interface is 0 (IF-MIB): a collector that knows only the name says `ifDescr.0`.
            at = row[0] if row[0] != "0" else None
            return {"interface": row[1], "port": position(row[1]), "index": at}
        index = index or (instance if instance.isdigit() else None)
    return {"interface": None, "port": None, "index": index}

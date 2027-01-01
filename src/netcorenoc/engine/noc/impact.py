"""What a case's faults reach: the circuits that pass there, and whose they are (ADR #609).

Two things say that a circuit is reached, and each is a fact somebody can check:

* **its own path names what failed** — a port in alarm, a device that does not answer, or the
  circuit itself, called by its name in the alarm (`ifAlias` is where networks write it);
* **the cables say so** — the two devices its path joins had a way between them, over the cables
  read or written down (ADR #608), and the failed ports and devices leave none.

When a way is left and it is a longer one, the circuit is *at risk*: it stands, on what protected
it. Nothing is guessed from what is not known — a circuit whose path names no element here, or two
that no cable ever joined, is not listed.

**It informs, and changes nothing**: neither which alarms go together, nor a case's priority. Pure.
"""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any, NamedTuple

from netcorenoc.ingest.vocabulary import cabling

__all__ = [
    "AFFECTED",
    "AT_RISK",
    "Fault",
    "Names",
    "Network",
    "Reach",
    "Reached",
    "faults",
    "over",
    "ports_of",
    "reached",
]

AFFECTED, AT_RISK = "affected", "at_risk"
#: The devices a longer way is looked for from; past it only a way that is gone is told.
MAX_SOURCES = 500
#: IF-MIB's own rows: what an OID under them ends in is the interface's number, where it has one: a
#: syslog line knows the name alone.
_IF_ROWS = re.compile(r"1\.3\.6\.1\.2\.1\.(?:2\.2\.1|31\.1\.1\.1)\.\d+(?:\.(\d+))?")
_IF_INDEX = "1.3.6.1.2.1.2.2.1.1"
#: Shelf, slot and port at the end of a port's name: 1/3/2, 1-3-2, 0.2.
_PLACE = re.compile(r"\d+(?:[/.:-]\d+)+$")
#: The same in what an alarm says besides its port: a power of -10.5, a cut at 18.4 km, a version,
#: an address and the time of day end so too, and none is a port (ADR #615).
_SAID_PLACE = re.compile(r"(?<![\d.:])\d+(?:[/-]\d+)+(?:\.\d+)?$")
#: What a circuit's sheet calls each of them, in that order.
_PLACES = (("shelf", "chassis", "rack", "fpc"), ("slot", "card", "module"), ("port", "interface"))
_PORT = re.compile(r"port|interface|line|client|tributary|lane")
#: A name shorter than this says nothing when it is found in the middle of an alarm.
_NAMING = 5
_OVER = re.compile(r"(ceased|decommissioned|deprovisioned|cancell?ed|terminated|retired)\b|not in ")


def _said(text: Any) -> str:
    return " ".join(str(text or "").split()).casefold()


@dataclass
class Fault:
    """What is wrong at one element: all of it (it does not answer), or some of its ports."""

    ne_id: int
    silent: bool = False
    since: float = 0.0  # when the first of it began; 0: nobody said
    names: dict[str, float] = field(default_factory=dict)  # what the alarms call the ports
    indexes: set[int] = field(default_factory=set)  # and their numbers (`ifIndex`)
    places: dict[tuple[int, ...], float] = field(default_factory=dict)  # shelf, slot, port
    text: str = ""  # everything the alarms say, for a circuit called by its name

    def at(self, port: str, index: int | None = None) -> bool:
        return self.silent or (index is not None and index in self.indexes) or port in self.names


def _place(name: str, form: re.Pattern[str] = _PLACE) -> tuple[int, ...]:
    found = form.search(name)
    return tuple(int(n) for n in re.findall(r"\d+", found.group(0))) if found else ()


def faults(alarms: Iterable[Mapping[str, Any]], silent_oid: str) -> dict[int, Fault]:
    """What the alarms say failed, by element. Each alarm: ``ne_id``, ``class_oid``, ``instance``,
    ``varbinds``, and ``since`` when the reader tells when."""
    out: dict[int, Fault] = {}
    for alarm in alarms:
        fault = out.setdefault(int(alarm["ne_id"]), Fault(int(alarm["ne_id"])))
        since = float(alarm.get("since") or 0.0)
        fault.since = min(fault.since or since, since)
        if alarm["class_oid"] == silent_oid:
            fault.silent, fault.since = True, since
            continue
        said = [str(alarm["instance"] or "")]
        ports = {0}  # which of them name the port, and not something about it
        for bound in alarm["varbinds"]:
            oid, value = str(bound.get("oid", "")), bound.get("value")
            if (row := _IF_ROWS.fullmatch(oid)) is not None:
                ports.add(len(said))
                if row.group(1):
                    fault.indexes.add(int(row.group(1)))
            if oid.startswith(_IF_INDEX) and str(value).isdigit():
                fault.indexes.add(int(str(value)))
            if isinstance(value, str) and len(value) <= 300:
                said.append(value)
        for n, text in enumerate(map(_said, said)):
            if len(text) > 1 and not text.isdigit():
                fault.names[text] = min(fault.names.get(text, since), since)
            if place := _place(text, _PLACE if n in ports else _SAID_PLACE):
                fault.places[place] = min(fault.places.get(place, since), since)
        fault.text += "\n" + "\n".join(map(_said, said))
    return out


Graph = dict[int, set[int]]


def _graph(joined: Iterable[tuple[int, int]]) -> Graph:
    out: Graph = {}
    for a, z in joined:
        out.setdefault(a, set()).add(z)
        out.setdefault(z, set()).add(a)
    return out


def _away(graph: Graph, source: int) -> dict[int, int]:
    """How many cables away everything is."""
    out, waiting = {source: 0}, deque([source])
    while waiting:
        here = waiting.popleft()
        for there in graph.get(here, ()):
            if there not in out:
                out[there] = out[here] + 1
                waiting.append(there)
    return out


def _parts(graph: Graph) -> dict[int, int]:
    """Which piece of the network each element is in."""
    out: dict[int, int] = {}
    for start in graph:
        if start not in out:
            out |= dict.fromkeys(_away(graph, start), start)
    return out


class Network:
    """The cables as they were, and as the faults leave them."""

    def __init__(self, cables: Iterable[Mapping[str, Any]], failed: Mapping[int, Fault]) -> None:
        whole, left = [], []
        for cable in cabling.one_each(cables):  # told twice, it is cut once
            a, z = int(cable[0]["a_ne_id"]), int(cable[0]["z_ne_id"])
            whole.append((a, z))
            ends = [(a, c["a_port"], c["a_index"]) for c in cable]
            ends += [(z, c["z_port"], c["z_index"]) for c in cable]
            if not any(
                ne in failed and failed[ne].at(_said(port), index) for ne, port, index in ends
            ):
                left.append((a, z))
        self.whole, self.left = _graph(whole), _graph(left)
        self.hurt = len(left) < len(whole)
        self._before, self._after = _parts(self.whole), _parts(self.left)
        self._ways: dict[int, tuple[dict[int, int], dict[int, int]]] = {}

    def lost(self, a: int, z: int) -> str | None:
        """What became of the way between two elements: gone, longer, or None when it is as it was
        or was never known."""
        if not self.hurt or a not in self._before or self._before[a] != self._before.get(z):
            return None
        if a not in self._after or self._after[a] != self._after.get(z):
            return AFFECTED
        if a not in self._ways:
            if len(self._ways) >= MAX_SOURCES:
                return None
            self._ways[a] = (_away(self.whole, a), _away(self.left, a))
        before, after = self._ways[a]
        return AT_RISK if after[z] > before[z] else None


@dataclass(frozen=True)
class Reached:
    circuit: Mapping[str, Any]
    state: str
    why: str
    since: float = 0.0  # 0: not known


@dataclass(frozen=True)
class Reach:
    """What was found, of how many circuits in service, and how many could not be judged: their
    path names no element here, so that nothing was found says nothing of them."""

    circuits: list[Reached]
    known: int
    unplaced: int


class Words(NamedTuple):
    """How a reason reads: while its fault stands, and once it is over."""

    alarm: str
    silent: str
    named: str
    cut: str
    longer: str


_IS = Words("is in alarm", "does not answer", "names it", "no way left", "are joined")
_WAS = Words("was in alarm", "did not answer", "named it", "no way was left", "were joined")


class Names:
    """Which element a circuit's path means: one of its own customer's by address or name, else
    the only one anywhere with that name — a circuit sold over somebody else's backbone."""

    def __init__(self, elements: Iterable[Mapping[str, Any]]) -> None:
        self._own: dict[tuple[int, str], int | None] = {}
        self._any: dict[str, int | None] = {}
        self.called: dict[int, set[str]] = {}
        for e in elements:
            ne_id, customer = int(e["id"]), int(e["organization_id"])
            called = {_said(e["label"]), _said(e["sys_name"])}
            called |= {_said(e["sys_name"]).partition(".")[0]}
            for name in called - {""}:
                self._any[name] = None if self._any.get(name, ne_id) != ne_id else ne_id
            self.called[ne_id] = (called | {_said(e["ip"])}) - {""}
            for name in self.called[ne_id]:
                known = self._own.get((customer, name), ne_id)
                self._own[customer, name] = ne_id if known == ne_id else None

    def of(self, customer: int, hop: Mapping[str, Any]) -> int | None:
        called = [_said(v) for v in (*hop["fields"].values(), hop["segment"], hop["site"])]
        for name in called:
            if (found := self._own.get((customer, name))) is not None:
                return found
        for name in called:
            if (customer, name) not in self._own and (found := self._any.get(name)) is not None:
                return found
        return None


def _hop_place(fields: Mapping[str, str]) -> tuple[int, ...]:
    """Shelf, slot and port of a hop written in columns of its own."""
    found = []
    for words in _PLACES:
        for key, value in fields.items():
            if value.isdigit() and any(word in key.casefold() for word in words):
                found.append(int(value))
                break
    return tuple(found) if len(found) > 1 else ()


def ports_of(hop: Mapping[str, Any], device: Collection[str]) -> list[str]:
    """The ports a hop is written with, as the circuit calls them. A sheet says its device's name
    and site too: only what is written as a port is one, and never the ``device`` itself."""
    out = []
    for key, value in hop["fields"].items():
        said = _said(value)
        if said and said not in device and (_PORT.search(key.casefold()) or _place(said)):
            out.append(str(value))
    place = _hop_place(hop["fields"])
    return [*out, "/".join(map(str, place))] if place else out


def _hit(hop: Mapping[str, Any], fault: Fault, device: Collection[str]) -> tuple[str, float] | None:
    """The port of ``hop`` that is in alarm, and since when."""
    for port in ports_of(hop, device):
        said, place = _said(port), _place(_said(port))
        if said in fault.names:
            return port, fault.names[said]
        if place and place in fault.places:
            return port, fault.places[place]
    return None


def _state(
    circuit: Mapping[str, Any],
    placed: Sequence[tuple[Mapping[str, Any], int]],
    failed: Mapping[int, Fault],
    names: Names,
    network: Network,
    called: Callable[[int], str],
    say: Words,
) -> tuple[str, str, float] | None:
    path = []
    for hop, ne_id in placed:
        path.append(ne_id)
        if (fault := failed.get(ne_id)) is None:
            continue
        if fault.silent:
            return AFFECTED, f"{called(ne_id)} {say.silent}", fault.since
        if (hit := _hit(hop, fault, names.called[ne_id])) is not None:
            return AFFECTED, f"{hit[0]} on {called(ne_id)} {say.alarm}", hit[1]
    name = _said(circuit["designation"])
    if len(name) >= _NAMING:
        for ne_id, fault in failed.items():
            if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", fault.text):
                return AFFECTED, f"an alarm on {called(ne_id)} {say.named}", fault.since
    longer = None
    for a, z in pairwise(path):
        lost = network.lost(a, z) if a != z else None
        if lost == AFFECTED:
            return AFFECTED, f"{say.cut} between {called(a)} and {called(z)}", 0.0
        if lost == AT_RISK and longer is None:
            longer = f"{called(a)} and {called(z)} {say.longer} by a longer way"
    return (AT_RISK, longer, 0.0) if longer else None


def over(circuit: Mapping[str, Any]) -> bool:
    """Whether its status says that it serves nobody any more."""
    return _OVER.match(_said(circuit["status"])) is not None


def reached(
    failed: Mapping[int, Fault],
    elements: Collection[Mapping[str, Any]],
    cables: Iterable[Mapping[str, Any]],
    circuits: Sequence[Mapping[str, Any]],
    sees: Callable[[int], bool],
    *,
    past: bool = False,
) -> Reach:
    """The circuits the faults reach, the affected first. An element ``sees`` refuses is counted
    with, and never named. ``past``: the faults are over, and ``why`` says what was."""
    network, names = Network(cables, failed), Names(elements)
    known = {int(e["id"]): str(e["label"] or e["sys_name"] or e["ip"]) for e in elements}

    def called(ne_id: int) -> str:
        return known.get(ne_id, "a device") if sees(ne_id) else "a device"

    out, served, unplaced = [], 0, 0
    for circuit in circuits:
        if over(circuit):
            continue
        served += 1
        customer = int(circuit["customer_id"])
        hops = [(hop, names.of(customer, hop)) for hop in circuit["path"]]
        placed = [(hop, ne_id) for hop, ne_id in hops if ne_id is not None]
        found = _state(circuit, placed, failed, names, network, called, _WAS if past else _IS)
        if found is not None:
            out.append(Reached(circuit, *found))
        elif not placed:
            unplaced += 1
    out.sort(key=lambda r: (r.state != AFFECTED, str(r.circuit["designation"])))
    return Reach(out, served, unplaced)

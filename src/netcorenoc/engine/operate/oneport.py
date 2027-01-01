"""One port, one alarm, whoever tells it: its trap by number, its syslog line by name (ADR #615).

A device says that a port went down twice where its broker takes syslog: a `linkDown` trap, on the
interface's number, and a line, on its name. As two alarms, each waited for a recovery of its own;
one that was lost left the fault, and the circuits over it, standing. So a port's alarm is kept
under one instance:

* **its number**, when a line names a port whose number is known here: from the wiring, from the
  ports that are read, or from what a trap of that port said before;
* **the instance it already has**, while it is active: a line that came first, from a port whose
  number nobody knew, keeps its alarm, and the trap that follows joins it, as its recovery does.

What the other of the two said stays in the alarm beside what is said now: the line says why, and
the trap carries what the network calls the port. A name that could be two ports is neither.

Only the port's own two notifications, and only where the broker takes syslog: nothing else has two
tongues. The caller holds the store lock.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, Any

from netcorenoc.ingest.vocabulary import known_oids, ports
from netcorenoc.ingest.wire.events import TrapEvent, Varbind

if TYPE_CHECKING:  # pragma: no cover - type-only, no runtime edge (tests/repo/test_layers.py)
    from netcorenoc.store import Store

__all__ = ["LINK_DOWN", "LINK_UP", "OnePort"]

LINK_DOWN = "1.3.6.1.6.3.1.1.5.3"
LINK_UP = known_oids.CLEAR_PAIR_SEEDS[LINK_DOWN]
_NAME = ports.NAMED[0].rstrip(".")
#: The elements kept for the next look at their ports; past it, the minute's own turn sees them.
MOST_MOVED = 200


class OnePort:
    """Which instance a port's alarm is kept under, and which elements just spoke of a port."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.moved: set[int] = set()

    def take_moved(self) -> set[int]:
        """The elements that said a port went down or came back since this was last asked."""
        moved, self.moved = self.moved, set()
        return moved

    async def settle(self, event: TrapEvent, ne_id: int, *, lines: bool) -> TrapEvent:
        """``event`` as its port's one alarm takes it. ``lines``: its broker takes syslog."""
        if event.trap_oid not in (LINK_DOWN, LINK_UP):
            return event
        if not event.own and len(self.moved) < MOST_MOVED:
            self.moved.add(ne_id)
        if not lines or not event.instance:
            return event
        fault = await self.store.class_id(LINK_DOWN, event.ts)
        if event.instance.isdigit():
            return await self._numbered(event, ne_id, fault)
        return await self._named(event, ne_id, fault)

    async def _named(self, event: TrapEvent, ne_id: int, fault: int) -> TrapEvent:
        """A line: under its port's number, unless its name already has the alarm."""
        name = event.instance
        if await self.store.active_port(ne_id, fault, name) is not None:
            return event
        known = await self.store.port_names(ne_id, fault)
        numbers = {number for number, called in known if ports.same(name, called)}
        if len(numbers) != 1:
            return event
        number = str(numbers.pop())
        said = [Varbind(oid=f"{known_oids.IF_INDEX_PREFIX}{number}", kind="Integer", value=number)]
        for vb in event.varbinds:
            oid = f"{_NAME}.{number}" if vb.oid == _NAME else vb.oid
            said.append(vb.model_copy(update={"oid": oid}))
        before = await self.store.active_port(ne_id, fault, number)
        return event.model_copy(update={"instance": number, "varbinds": _with(said, before)})

    async def _numbered(self, event: TrapEvent, ne_id: int, fault: int) -> TrapEvent:
        """A trap: under the name its port's alarm has, when a line raised it first."""
        lines = await self.store.active_named_ports(ne_id, fault)
        if not lines:
            return event
        said = {vb.oid: vb.value for vb in event.varbinds}
        called = [said[c + event.instance] for c in ports.NAMED if said.get(c + event.instance)]
        called += [
            name
            for number, name in await self.store.port_names(ne_id, fault)
            if str(number) == event.instance
        ]
        for name, before in lines.items():
            if any(ports.same(name, one) for one in called):
                varbinds = _with(event.varbinds, before)
                return event.model_copy(update={"instance": name, "varbinds": varbinds})
        return event


def _with(said: list[Varbind], before: Iterable[Mapping[str, Any]] | None) -> list[Varbind]:
    """What is said now, and what the alarm carries that it does not speak of. What the appliance
    itself said of the port goes: the device has spoken."""
    oids = {vb.oid for vb in said} | {_NAME}
    kept = [vb for vb in before or () if vb["kind"] != "own" and vb["oid"] not in oids]
    return [*said, *(Varbind(**vb) for vb in kept)]

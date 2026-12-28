"""Reading a broker's wiring from its devices, by LLDP (ADR #608).

**Asked for, and with the credentials it was given.** A broker's wiring is read once an admin says
so, over SNMP, and only of the elements whose vault credential a custodian let the appliance use:
the same two switches a routine's `snmp_get` waits for. It reads; it changes nothing.

A round reads every such element of the broker, a few at a time, in a thread of its own: decoding
a thousand interfaces is work, and the trap path shares this process. What a device says of itself
and of its neighbours is text it chose, so it is cut to size here and never shown as anything else.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import Awaitable, Callable, Coroutine, Mapping, Sequence
from typing import TYPE_CHECKING, Any

from netcorenoc.crosscutting.auditing import audit
from netcorenoc.crosscutting.sealing.vault import VaultError
from netcorenoc.engine.noc import kinds, lldp, snmp, stepact
from netcorenoc.store.network.wiring import KEEP_S

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["EVERY_S", "KINDS", "SOURCE", "Wiring", "last_key", "meta_key", "on"]

log = logging.getLogger("netcorenoc")

SOURCE = "lldp"
#: Cabling changes with somebody's hand on it; a few times a day is often enough to see it.
EVERY_S = 6 * 3600.0
LOOK_S = 15.0
CONCURRENCY = 8
KINDS = kinds.NETWORK_KINDS
#: The names of neighbours that are no element here, kept for the screen.
STRANGERS = 20

Walker = Callable[[Mapping[str, Any], Mapping[str, str], Sequence[str]], Awaitable[lldp.Values]]


def meta_key(broker_id: int) -> str:
    return f"config.wiring.broker.{int(broker_id)}"


def last_key(broker_id: int) -> str:
    return f"wiring.last.broker.{int(broker_id)}"


class Wiring:
    """The rounds, and which brokers are waiting for one now."""

    def __init__(self, store: Store, walk: Walker = snmp.walk) -> None:
        self.store, self.walk = store, walk
        self.asked: set[int] = set()
        self.reading: int | None = None

    def ask(self, broker_id: int) -> None:
        """Somebody wants it read now: the next look does."""
        self.asked.add(broker_id)

    def waiting(self, broker_id: int) -> bool:
        return broker_id in self.asked or self.reading == broker_id

    async def due(self, now: float) -> list[int]:
        """The brokers to read: switched on, reached from here, and not read for a while."""
        out = []
        async with self.store.reading():
            for broker in await self.store.broker_routes():
                broker_id = int(broker["id"])
                if broker["intake"] == "proxy" or not on(
                    await self.store.get_meta(meta_key(broker_id))
                ):
                    continue
                last = json.loads(await self.store.get_meta(last_key(broker_id)) or "{}")
                if broker_id in self.asked or now - float(last.get("at", 0.0)) >= EVERY_S:
                    out.append(broker_id)
        return out

    async def _open(self, element: Mapping[str, Any]) -> tuple[Any, Any] | None:
        try:
            return await stepact.credential(
                self.store,
                str(element["ip"]),
                KINDS,
                "view_only",
                [int(element["organization_id"])],
            )
        except VaultError:
            log.warning("wiring: the credential of element %s cannot be opened", element["id"])
            return None

    async def _read(self, opened: Mapping[int, tuple[Any, Any]]) -> dict[int, lldp.Device | str]:
        """Each element read, or why it was not."""
        gate = asyncio.Semaphore(CONCURRENCY)

        async def one(ne_id: int) -> tuple[int, lldp.Device | str]:
            row, fields = opened[ne_id]
            async with gate:
                try:
                    return ne_id, lldp.read(await self.walk(row, fields, lldp.ROOTS))
                except snmp.SnmpError as exc:
                    return ne_id, str(exc)[:200]
                except Exception as exc:  # what a device answers is no reason to stop the round
                    log.warning("wiring: element %s: %s", ne_id, type(exc).__name__)
                    return ne_id, f"not understood: {type(exc).__name__}"

        return dict(await asyncio.gather(*(one(ne_id) for ne_id in opened)))

    async def round(self, broker_id: int, now: float) -> dict[str, Any]:
        """Read one broker's wiring and keep it; what the broker's page says of it."""
        async with self.store.reading():
            elements = await self.store.wiring_elements(broker_id, KINDS)
            owned = await self.store.elements_owned({int(e["organization_id"]) for e in elements})
        opened = {}
        for element in elements:
            if element["readable"] and (found := await self._open(element)) is not None:
                opened[int(element["id"])] = found
        answers = await _apart(lambda: self._read(opened))
        devices = {n: d for n, d in answers.items() if isinstance(d, lldp.Device)}
        cables, strangers = _cables(devices, elements, owned)
        last = {
            "at": now,
            "elements": len(elements),
            "asked": len(opened),
            "read": len(devices),
            "strangers": sorted({s.name or s.chassis for _ne, s in strangers} - {""})[:STRANGERS],
            "failed": {str(n): why for n, why in answers.items() if isinstance(why, str)},
        }
        async with self.store.lock:
            rows = [(c.a, c.a_port, c.a_index, c.z, c.z_port, c.z_index) for c in sorted(cables)]
            last["cables"] = await self.store.cables_said(SOURCE, rows, now)
            if devices:
                await self.store.cables_unsaid(SOURCE, now - KEEP_S, devices)
                await self.store.names_said(
                    ((n, d.name) for n, d in devices.items() if d.name), now
                )
            await self.store.set_meta(last_key(broker_id), json.dumps(last))
            await audit.write_event(
                self.store,
                ts=now,
                actor="system",
                role=None,
                source_ip=None,
                action="ingest.wiring.read",
                outcome="ok",
                object_type="broker",
                object_id=str(broker_id),
                details={
                    **{k: last[k] for k in ("asked", "read", "cables")},
                    # Which credentials it signed in with: a custodian's question, answered.
                    "credentials": sorted({int(row["id"]) for row, _ in opened.values()})[:100],
                },
            )
            await self.store.commit()
        return last

    async def turn(self, now: float) -> None:
        for broker_id in await self.due(now):
            self.reading = broker_id
            self.asked.discard(broker_id)
            try:
                await self.round(broker_id, now)
            finally:
                self.reading = None

    async def loop(self) -> None:
        """The supervised loop (`runner.py`)."""
        while True:
            await self.turn(time.time())
            await asyncio.sleep(LOOK_S if not self.asked else 1.0)


async def _apart[T](work: Callable[[], Coroutine[Any, Any, T]]) -> T:
    """Run ``work`` on a thread and an event loop of its own; cancelled here, it stops there."""
    running: list[tuple[asyncio.AbstractEventLoop, asyncio.Task[T]]] = []

    async def main() -> T:
        task = asyncio.ensure_future(work())
        running.append((asyncio.get_running_loop(), task))
        return await task

    try:
        return await asyncio.to_thread(lambda: asyncio.run(main()))
    except asyncio.CancelledError:
        for loop, task in running:
            with contextlib.suppress(RuntimeError):  # it finished in between
                loop.call_soon_threadsafe(task.cancel)
        raise


def on(text: str | None) -> bool:
    """Whether a broker's wiring is read; off until an admin says so."""
    try:
        return bool(json.loads(text or "{}").get("lldp", False))
    except ValueError, AttributeError:
        return False


def _cables(
    devices: Mapping[int, lldp.Device],
    elements: Sequence[Mapping[str, Any]],
    owned: Sequence[Mapping[str, Any]],
) -> tuple[set[lldp.Cable], list[tuple[int, lldp.Neighbour]]]:
    """The cables each customer's devices describe, among that customer's elements alone."""
    owner = {int(e["id"]): int(e["organization_id"]) for e in elements}
    cables: set[lldp.Cable] = set()
    strangers: list[tuple[int, lldp.Neighbour]] = []
    for customer in sorted(set(owner.values())):
        mine = [e for e in owned if int(e["organization_id"]) == customer]
        here = {str(e["ip"]): int(e["id"]) for e in elements if owner[int(e["id"])] == customer}
        elsewhere: dict[str, set[int]] = {}
        names: dict[str, set[int]] = {}
        for e in mine:
            elsewhere.setdefault(str(e["ip"]), set()).add(int(e["id"]))
            for name in {str(e["label"] or "").casefold(), str(e["sys_name"]).casefold()} - {""}:
                names.setdefault(name, set()).add(int(e["id"]))

        def at(_ne_id: int, address: str, here: Any = here, away: Any = elsewhere) -> int | None:
            found = away.get(address, set())
            return here.get(address) or (min(found) if len(found) == 1 else None)

        some, unknown = lldp.cables(
            {n: d for n, d in devices.items() if owner[n] == customer},
            at,
            {name: min(ids) for name, ids in names.items() if len(ids) == 1},
        )
        cables |= some
        strangers += unknown
    return cables, strangers

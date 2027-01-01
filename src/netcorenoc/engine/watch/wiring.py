"""Reading a broker's wiring from its devices, by LLDP (ADR #608).

**Asked for, and with the broker's own access** (ADR #612). A broker's wiring is read once an admin
says so, over SNMP, and only of the elements the broker was given an access for. It reads; it
changes nothing. Where a remote proxy is what reaches them, the proxy reads them (`reader.py`).

What a device says of itself and of its neighbours is text it chose, so it is cut to size here and
never shown as anything else.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

from netcorenoc.crosscutting.auditing import audit
from netcorenoc.engine.watch import lldp
from netcorenoc.engine.watch.reader import Job, Reader
from netcorenoc.ingest.wire.reading import Reading
from netcorenoc.store.network.wiring import KEEP_S

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["EVERY_S", "SOURCE", "Wiring", "last_key", "meta_key", "on"]

SOURCE = "lldp"
#: Cabling changes with somebody's hand on it; a few times a day is often enough to see it.
EVERY_S = 6 * 3600.0
LOOK_S = 15.0
#: The most one round may take, however many devices do not answer.
ROUND_S = 900.0
#: The names of neighbours that are no element here, kept for the screen.
STRANGERS = 20


def meta_key(broker_id: int) -> str:
    return f"config.wiring.broker.{int(broker_id)}"


def last_key(broker_id: int) -> str:
    return f"wiring.last.broker.{int(broker_id)}"


class Wiring:
    """The rounds, and which brokers are waiting for one now."""

    def __init__(self, store: Store, reader: Reader) -> None:
        self.store, self.reader = store, reader
        self.asked: set[int] = set()
        self.reading: set[int] = set()

    def ask(self, broker_id: int) -> None:
        """Somebody wants it read now: the next look does."""
        self.asked.add(broker_id)

    def waiting(self, broker_id: int) -> bool:
        return broker_id in self.asked or broker_id in self.reading

    async def due(self, now: float) -> list[dict[str, Any]]:
        """The brokers to read: switched on, and not read for a while."""
        out = []
        async with self.store.reading():
            for broker in await self.store.broker_routes():
                broker_id = int(broker["id"])
                if not on(await self.store.get_meta(meta_key(broker_id))):
                    continue
                last = json.loads(await self.store.get_meta(last_key(broker_id)) or "{}")
                if broker_id in self.asked or now - float(last.get("at", 0.0)) >= EVERY_S:
                    out.append(broker)
        return out

    async def round(self, broker: Mapping[str, Any], now: float) -> dict[str, Any]:
        """Read one broker's wiring and keep it; what the broker's page says of it."""
        broker_id = int(broker["id"])
        async with self.store.reading():
            elements = await self.store.wiring_elements(broker_id)
            owned = await self.store.elements_owned({int(e["organization_id"]) for e in elements})
        jobs = {int(e["id"]): Job(str(e["ip"]), walk=lldp.ROOTS) for e in elements if e["readable"]}
        came = await self.reader.read(broker, jobs.values(), within=ROUND_S)
        readings = {ne_id: came[job.id] for ne_id, job in jobs.items()}
        answers = await asyncio.to_thread(_understood, readings)
        devices = {n: d for n, d in answers.items() if isinstance(d, lldp.Device)}
        cables, strangers = _cables(devices, elements, owned)
        last = {
            "at": now,
            "elements": len(elements),
            "asked": len(jobs),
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
                    # Which of the broker's accesses it signed in with.
                    "access": sorted({r.by for r in readings.values() if r.by})[:100],
                },
            )
            await self.store.commit()
        return last

    async def turn(self, now: float) -> None:
        """The brokers that are due, together: one whose proxy is slow keeps no other waiting."""
        asked = set(self.asked)
        due = {int(broker["id"]): broker for broker in await self.due(now)}
        self.reading |= set(due)
        self.asked -= asked  # and of one that reads none, nothing waits
        try:
            await asyncio.gather(*(self.round(broker, now) for broker in due.values()))
        finally:
            self.reading -= set(due)

    async def loop(self) -> None:
        """The supervised loop (`runner.py`)."""
        while True:
            await self.turn(time.time())
            await asyncio.sleep(LOOK_S if not self.asked else 1.0)


def _understood(readings: Mapping[int, Reading]) -> dict[int, lldp.Device | str]:
    """Each element's neighbours, or why they are not known."""
    out: dict[int, lldp.Device | str] = {}
    for ne_id, reading in readings.items():
        try:
            out[ne_id] = reading.error or lldp.read(reading.values)
        except (ValueError, KeyError, IndexError) as exc:  # a device answers what it likes
            out[ne_id] = f"not understood ({type(exc).__name__})"
    return out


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

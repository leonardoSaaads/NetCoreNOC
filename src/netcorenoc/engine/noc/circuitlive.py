"""The circuits as they are now, read from the database (ADR #614).

Two callers: the pages and tools that show a circuit's state, and the loop that reads the ports
(`engine/watch/ports.py`), which asks here which ones the circuits pass — the broker's side knows
no circuit, and is only told ports.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable, Collection, Mapping
from typing import TYPE_CHECKING, Any

from netcorenoc.engine.noc import circuitstate, impact
from netcorenoc.engine.noc.circuitstate import View
from netcorenoc.ingest.vocabulary import own

if TYPE_CHECKING:  # pragma: no cover - type-only, no runtime edge
    from netcorenoc.store import Store

__all__ = ["LINK_DOWN", "views", "wanted"]

#: `linkDown`: a port that is down, whatever severity somebody gave it.
LINK_DOWN = "1.3.6.1.6.3.1.1.5.3"


async def views(
    store: Store,
    customers: Collection[int] | None,
    sees: Callable[[int], bool],
    *,
    of: Collection[int] | None = None,
    released_only: bool = False,
) -> tuple[list[dict[str, Any]], dict[int, View]]:
    """The circuits of ``of`` (None: of every customer in ``customers``, which is what the reader
    may see; None there: all), and each one as it is."""
    async with store.reading():
        circuits = await store.impact_circuits(
            customers if of is None else of, (), released_only=released_only
        )
        if not circuits:
            return [], {}
        elements = await store.elements_owned(customers)
        cables = await store.cables(customers)
        alarms = await store.active_faults(customers, (own.SILENT, LINK_DOWN))
        ports = await store.ports_of([int(e["id"]) for e in elements])
    failed = impact.faults((a for a in alarms if sees(a["ne_id"])), own.SILENT)
    seen = await asyncio.to_thread(
        circuitstate.view, circuits, elements, cables, failed, ports, sees, time.time()
    )
    return circuits, seen


async def wanted(store: Store) -> Mapping[int, Collection[str]]:
    """The ports to read: those the circuits of the customers whose broker lends itself pass."""
    async with store.reading():
        whose = await store.lent_elements()
        customers = set(whose.values())
        if not customers:
            return {}
        circuits = await store.impact_circuits(customers, (), released_only=False)
        elements = await store.elements_owned(customers)
    names = impact.Names(elements)
    return await asyncio.to_thread(circuitstate.marks, circuits, names, whose)

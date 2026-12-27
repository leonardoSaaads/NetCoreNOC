"""A case's ticket in its customer's own desk: linked, and followed while the case lives (ADR #584).

**One case, one ticket of each plugin.** It is linked when an action saves what names it there
(:func:`remember`): the one the plugin opened, or one a person typed (:func:`link`).

**The linked tickets are asked for by name**, every few seconds, and never "what changed since":
no clock of ours meets a clock of theirs, an hour without answers loses nothing, and a desk with a
million tickets is asked about the ten that are ours. What people wrote on one is read only when it
changed, and only what was written since it was linked.

**Nothing goes round.** What the plugin writes on a ticket begins as its document says
(``notes.mine``) and is not read back; what it read goes on the case under its own name and is not
told to it again (`fanout.py`), though the customer's other plugins hear it.

**A status is news, not an order.** The NOC's case is not resolved because somebody closed the
customer's ticket: it is written on the case, and a case that waited, or an agent that has it, looks
again (`engine/noc/answered.py`).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

from netcorenoc.engine.noc import case_ops, cases
from netcorenoc.engine.noc.answered import customer_wrote
from netcorenoc.engine.noc.case_ops import SYSTEM, Actor
from netcorenoc.engine.plugins import listen, live
from netcorenoc.engine.plugins.call import CallError
from netcorenoc.engine.plugins.live import Live, Said, There

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["follow_once", "link", "remember"]

#: The tickets one pass asks about: what a desk answers at once, or one after another.
AT_ONCE, ONE_BY_ONE = 100, 20
#: How far the two sides' clocks may be apart: a note this much older than the last look is new
#: when nobody has read it.
SKEW_S = 300.0

Row = Mapping[str, Any]


async def remember(
    store: Store,
    plugin: Live,
    plugin_id: int,
    situation_id: int,
    saved: Mapping[str, str],
    more: Mapping[str, Any],
    now: float,
    by: Actor = SYSTEM,
) -> str:
    """Keep what an action saved, under the lock; and when it names the case's ticket, link it and
    say so on the case. The name of a ticket just linked, for people."""
    await store.plugin_remember(plugin_id, situation_id, saved, now)
    wanted = plugin.manifest.ticket
    if wanted is None or wanted.saved not in saved:
        return ""
    kept = await store.plugin_kept(plugin_id, situation_id)
    ticket, name, url = plugin.called(kept, more)
    if not await store.ticket_link(plugin_id, situation_id, ticket, name, url, now):
        return ""
    said = f"{by.name} linked {name}" if by is not SYSTEM else f"Its ticket is {name}"
    await case_ops.event(store, situation_id, f"{said} in {plugin.name}.", now, by)
    return name


async def link(
    store: Store, row: Row, situation_id: int, typed: str, case: Mapping[str, Any], by: Actor
) -> str:
    """Make the ticket somebody typed the case's, in the place of the one it had; its name.
    :class:`CallError` when the other side knows no such ticket."""
    plugin, plugin_id = live.opened(row), int(row["id"])
    wanted = plugin.manifest.ticket
    if wanted is None or wanted.link is None:
        raise CallError("this plugin links no ticket", again=False)
    _taken, saved = await asyncio.to_thread(plugin.do, wanted.link, {**case, "ticket": typed})
    if not saved.get(wanted.saved):
        raise CallError(f"{plugin.name} has no ticket called {typed}", again=False)
    async with store.lock:
        await store.ticket_forget(plugin_id, situation_id)
        name = await remember(store, plugin, plugin_id, situation_id, saved, case, time.time(), by)
        await (store.commit() if name else store.rollback())
    if not name:
        raise CallError("that case is not this customer's alone", again=False)
    return name


def _state(there: There | None) -> str:
    return "missing" if there is None else "over" if there.over else "open"


def _moved(one: Row, there: There | None, name: str) -> str:
    """What to say on the case about how its ticket is now; empty when it is as it was."""
    if there is None:
        gone = f"{one['name']} is no longer in {name}, or its account does not see it."
        return gone if one["state"] != "missing" else ""
    if there.status == one["status"] or (one["state"] is None and not there.over):
        return ""
    was = f"{one['status']} → " if one["status"] else ""
    return f"{one['name']} in {name}: {was}{there.status}."


async def _take(
    store: Store,
    row: Row,
    plugin: Live,
    one: Row,
    there: There | None,
    notes: list[Said],
    at: float,
) -> None:
    """What one ticket says now, on its case: in one transaction, so it is said once."""
    plugin_id, sid, state = int(row["id"]), int(one["situation_id"]), _state(there)
    async with store.lock:
        seen = await store.plugin_heard(plugin_id, int(row["version"])) and await store.ticket_seen(
            plugin_id,
            sid,
            one["ticket"],
            status=one["status"] if there is None else there.status,
            state=state,
            mark="" if there is None else there.mark,
            at=at,
        )
        case = await store.noc_case(sid) if seen else None
        if case is None or case["status"] in cases.FROZEN:
            await store.rollback()  # changed, unlinked, closed or another's while it was asked for
            return
        now, since = time.time(), max(one["linked_at"], one["seen_at"] or 0.0) - SKEW_S
        known = await store.posts_by(sid, [listen.author_ref(plugin, n) for n in notes])
        for note in notes:
            if listen.author_ref(plugin, note) in known or (note.at or now) < since:
                continue
            await listen.post(store, plugin, note, note.text, case, now)
            case = await store.noc_case(sid) or case
        live_here = case["status"] in cases.LIVE
        if (said := _moved(one, there, plugin.name)) and (live_here or state != "over"):
            await case_ops.event(store, sid, said, now)
        if live_here and "over" in (state, one["state"]) and state != one["state"]:
            await customer_wrote(store, case, "customer_ticket", now)
        await store.commit()


async def _look(store: Store, row: Row, plugin: Live, linked: Sequence[Row]) -> None:
    """One request's tickets, and the notes of those that changed."""
    at, same = time.time(), []
    named = list(dict.fromkeys(str(one["ticket"]) for one in linked))  # two cases may share one
    there = await asyncio.to_thread(plugin.tickets, named)
    for one in linked:
        now = there.get(str(one["ticket"]))
        if one["state"] == _state(now) and one["mark"] == ("" if now is None else now.mark):
            same.append(int(one["situation_id"]))
            continue
        notes = [] if now is None else await asyncio.to_thread(plugin.notes, now)
        await _take(store, row, plugin, one, now, notes, at)
    if same:
        async with store.lock:
            if await store.plugin_heard(int(row["id"]), int(row["version"])):
                await store.tickets_same(int(row["id"]), same, at)
            await store.commit()


async def follow_once(store: Store, plugin_id: int) -> int:
    """Read a plugin's linked tickets once; how many. A plugin at fault raises
    :class:`~netcorenoc.engine.plugins.call.CallError`, and the next look goes on from there."""
    async with store.reading():
        row = await store.plugin_live(plugin_id)
        linked = [] if row is None else await store.tickets_linked(plugin_id, AT_ONCE)
    if row is None or not linked:
        return 0
    plugin = live.opened(row)
    ticket = plugin.manifest.ticket
    if ticket is None:
        return 0
    each = [linked] if ticket.items else [[one] for one in linked[:ONE_BY_ONE]]
    for n, some in enumerate(each):
        if n:
            await asyncio.sleep(plugin.manifest.pace)
        await _look(store, row, plugin, some)
    return sum(len(some) for some in each)

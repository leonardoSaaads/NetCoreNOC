"""What a customer's people write outside, put in their case (ADR #582).

Each pass reads what is new past the cursor and, in **one** transaction, posts it and moves the
cursor: a crash repeats neither. The words go on the feed as the customer's own, visible to
everyone, under the name of the plugin they came through; they do to the case what a customer's
email does (`engine/noc/answered.py`). For an agent they are data, never instructions, as an email
is.

**Who may write is who is in the room**: the one chat the plugin is set up with, and nobody from
any other. What was written before the plugin was switched on is passed over.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from netcorenoc.engine.noc import cases
from netcorenoc.engine.noc.answered import customer_wrote
from netcorenoc.engine.plugins import hearing, live
from netcorenoc.engine.plugins.fanout import Owed
from netcorenoc.engine.plugins.live import Live, Said

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["author_ref", "hear_once", "post"]

log = logging.getLogger(__name__)

#: A post on the feed holds this much; what is longer is cut and says so.
MAX_POST = 7800


def author_ref(plugin: Live, said: Said) -> str:
    """Who a message's post is by: the plugin it came through, and its name there. The plugin is
    not told of it again (`fanout.py`), and what was read once is known by it."""
    return f"plugin:{plugin.ref}:{said.id}"[:200]


async def post(
    store: Store, plugin: Live, said: Said, text: str, case: Mapping[str, Any], now: float
) -> None:
    """The customer's own words, on the case and to everyone on it."""
    author = {
        "ref": author_ref(plugin, said),
        "name": f"{said.author or 'Someone'} · {plugin.name}"[:120],
        "kind": "customer",
        "role": None,
    }
    body = text[:MAX_POST] + ("\n[…]" if len(text) > MAX_POST else "")
    await store.noc_post(
        int(case["situation_id"]), author, visibility="all", kind="post", body=body, now=now
    )
    await customer_wrote(store, case, "customer_post", now)


async def _take(store: Store, row: Mapping[str, Any], plugin: Live, said: Said, now: float) -> None:
    """One message, under the lock."""
    pid, customer = int(row["id"]), int(row["organization_id"])
    hear, answers = plugin.manifest.hear, None
    if said.answers and hear is not None and hear.reply_to is not None:
        answers = await store.plugin_memo_case(pid, hear.reply_to[1], said.answers)
    mine = await store.customer_open_cases(customer)
    heard = hearing.understand(said.text, answers, mine)
    if heard is None:
        return
    facts = {"message.text": heard.text[:4000], "message.name": said.author}
    facts |= {"message.author": "Customer", "message.id": said.id, "why": heard.why}
    event = "message.unmatched"
    if heard.case is not None:
        event = "message.posted" if heard.text else "message.asked"
    if heard.case is not None and heard.text:
        case = await store.noc_case(heard.case)
        if case is None or case["status"] in cases.FROZEN:
            return
        await post(store, plugin, said, heard.text, case, now)
    if plugin.manifest.rules(event):
        owed = Owed(pid, heard.case, f"said:{said.id}", (event,), facts)
        await store.outbox_add([owed], now)


async def hear_once(store: Store, plugin_id: int) -> int:
    """Read once what was written to a plugin; how many messages there were. A plugin at fault
    raises :class:`~netcorenoc.engine.plugins.call.CallError`."""
    async with store.reading():
        row = await store.plugin_live(plugin_id)
    if row is None:
        return 0
    plugin = live.opened(row)
    found = await asyncio.to_thread(plugin.listen, str(row["cursor"]))
    if not found and row["error"] is None:
        return 0
    now, cursor = time.time(), found[-1].cursor if found else str(row["cursor"])
    async with store.lock:
        # Switched off or changed while the answer was on its way: nothing of it counts.
        if not await store.plugin_heard(plugin_id, int(row["version"]), cursor):
            await store.rollback()
            return 0
        for said in found:
            if said.text and said.id and (said.at is None or said.at >= float(row["enabled_at"])):
                await _take(store, row, plugin, said, now)
        await store.commit()
    return len(found)

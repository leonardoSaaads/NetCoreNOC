"""The plugins' loop: what happened becomes what each is owed, and it is told (ADR #580).

Every couple of seconds, on the leader:

1. **Taken in** (:func:`take_in`): what happened on the cases, and the cases nobody took in time,
   become one row in the outbox for each plugin of that customer with a rule for it, in the
   transaction that marks them read. A crash before it leaves them unread; after, owed.
2. **Told** (:class:`Courier`): each plugin has its own worker, so one that does not answer holds
   back nobody else, of its customer or of another. It follows its document's rules from top to
   bottom, in the order things happened, one request at a time, at the document's pace.
3. **Heard**: a plugin that listens is asked, every few seconds, what was written there
   (`listen.py`), and one with tickets how those of its customer's cases are (`tickets.py`).

**A plugin at fault waits; one thing at fault is given up on.** No answer, a limit or a revoked
token stop the plugin: what it is owed waits and is tried again, after what the other side asked for
or :func:`backoff`. What the other side will never accept is set aside with its reason, and the next
goes.

**Told at least once.** An answer is recorded after it arrives, so a process that stops between the
two makes that request again: the rules behind it are not repeated, the one it was at is. PagerDuty
and a signed receiver recognise it by its key; a chat shows it twice. The other choice, recording
first, is a night nobody was called.

**Nothing stale is told** (:func:`_stale`), and after a day a notice is given up on. The network is
never touched under ``store.lock``.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import random
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import TYPE_CHECKING, Any

from netcorenoc.crosscutting.mailing import mail
from netcorenoc.engine.noc.kpi import TAKE_TARGET_S
from netcorenoc.engine.plugins import fanout, inventory, live, tickets, values
from netcorenoc.engine.plugins.call import CallError
from netcorenoc.engine.plugins.listen import hear_once
from netcorenoc.engine.plugins.live import Live, NotTrustedError
from netcorenoc.engine.plugins.manifest import parse
from netcorenoc.engine.plugins.model import CASE_EVENTS, Rule
from netcorenoc.store import STORAGE_ERRORS

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = [
    "KEEP_S",
    "LOOK_EVERY_S",
    "Courier",
    "backoff",
    "console_address",
    "plugin_loop",
    "take_in",
]

log = logging.getLogger(__name__)

LOOK_EVERY_S = 2.0
#: Changes, and late cases, read at once.
PER_PASS = 200
#: A case late for longer than this when it is first seen late is old news.
LATE_NEWS_S = 3600.0
#: What was not taken in a day is given up on.
KEEP_S = 86_400.0
#: How long the history is kept, and how often it is swept.
HISTORY_S = 30 * 86_400.0
SWEEP_EVERY_S = 3600.0
#: The first wait after a failure, and the longest: a pager is worth trying every few minutes.
RETRY_S, RETRY_MAX_S = 5.0, 300.0
#: The longest the other side is believed when it says how long to wait.
ASKED_MAX_S = 3600.0


def backoff(failures: int) -> float:
    """Seconds until the next attempt: twice as long each time, never at the same instant."""
    wait = min(RETRY_S * 2.0 ** min(failures, 10), RETRY_MAX_S)
    return wait * random.uniform(0.8, 1.2)  # nosec B311 - spread, not a secret


async def console_address(store: Store) -> str:
    """The console's address as people reach it: the one set for email, else for single sign-on."""
    address = mail.from_document(await store.get_meta(mail.META_KEY)).public_url
    return (address or (await store.sso_config()).public_url).rstrip("/")


def _listener(row: Mapping[str, Any]) -> fanout.Listener:
    manifest = parse(str(row["document"]))
    return fanout.Listener(
        plugin_id=int(row["id"]),
        ref=str(row["ref"]),
        customer_id=int(row["organization_id"]),
        since=float(row["enabled_at"]),
        events=frozenset(e for e in CASE_EVENTS if manifest.rules(e)),
    )


async def take_in(store: Store, now: float) -> int:
    """What happened since the last look, into the outbox; how many things it owes."""
    async with store.reading():
        on = [_listener(row) for row in await store.plugins_live()]
        if not on:
            return 0
        changes = await store.case_changes(PER_PASS)
        late = await store.cases_late(TAKE_TARGET_S, now, now - LATE_NEWS_S, PER_PASS)
    owed = fanout.plan(on, changes, late)
    if not owed and not changes:
        return 0
    async with store.lock:
        added = await store.outbox_add(owed, now)
        if changes:
            await store.case_changes_read(int(changes[-1]["id"]))
        await store.commit()
    return added


def _stale(owed: Mapping[str, Any], status: str, now: float) -> tuple[str, str] | None:
    """How something that should not be told any more ends, and why; None while it should."""
    if now - owed["created_at"] > KEEP_S:
        return "failed", f"not taken in a day: {owed['detail'] or 'it was switched off'}"
    events = set(owed["events"])
    if owed["step"] or events & {"case.message", *_ANSWERS}:
        return None
    if status in values.OVER and "case.resolved" not in events:
        return "skipped", "the case was over before it could be told"
    if events == {"case.late"} and status != "queue":
        return "skipped", "somebody took it before it could be told"
    if events == {"case.changed"} and owed["followed"]:
        return "skipped", "a newer one follows"
    if events == {"case.resolved"} and owed["missed"]:
        return "skipped", "nobody there had been told about the case"
    return None


def _again_from(plugin: Live, rules: Sequence[Rule], failed: int, step: int) -> int:
    """Where to go on when a rule failed. Its request may have arrived with only the answer lost, so
    what was read just before it is read again: a ticket that was opened after all is found there,
    and not opened twice."""
    while failed and not plugin.changes(rules[failed - 1].do):
        failed -= 1
    return min(failed, step)


_ANSWERS = ("message.posted", "message.asked", "message.unmatched")


class _Given:
    """One thing to tell, with everything its rules may name."""

    def __init__(self, plugin: Live, owed: Mapping[str, Any], base: Mapping[str, Any]) -> None:
        self.plugin, self.owed, self.base = plugin, owed, base
        self.kept: dict[str, str] = dict(owed["kept"])
        self.did: list[str] = [d for d in str(owed["did"]).split(", ") if d]

    def more(self, event: str, case: Mapping[str, Any] | None) -> dict[str, Any]:
        facts = self.owed["facts"]
        said = values.line(event, facts, case or {})
        happened = values.of_event(
            event, str(self.owed["key"]), float(self.owed["created_at"]), said
        )
        words = {k: v for k, v in facts.items() if k.startswith("message.")}
        kept = {f"kept.{k}": v for k, v in self.kept.items()}
        return {**self.base, **happened, **words, **kept}

    def chosen(self, case: Mapping[str, Any] | None) -> tuple[str, tuple[Rule, ...]] | None:
        """The first of the things that happened that a rule speaks for now."""
        for event in self.owed["events"]:
            rules, more = self.plugin.manifest.rules(event), self.more(event, case)
            if any(self.plugin.fires(rule, more) for rule in rules[self.owed["step"] :]):
                return event, rules
        return None


class Courier:
    """One worker for each plugin that has something waiting, one for each that listens, one for
    each that has tickets and one for each that has an inventory to read."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.working: dict[tuple[str, int], asyncio.Task[None]] = {}
        self.asked: dict[tuple[str, int], float] = {}

    async def look(self, now: float) -> None:
        """Start a worker for each plugin that is due and has none."""
        for done in [key for key, task in self.working.items() if task.done()]:
            task = self.working.pop(done)
            if not task.cancelled() and (exc := task.exception()) is not None:
                log.error("plugin %s: its worker stopped", done[1], exc_info=exc)
        async with self.store.reading():
            due = await self.store.outbox_due(now)
            ears = await self.store.plugins_live(now)
        for plugin_id in due:
            self._start("tell", plugin_id, self._tell)
        for row in ears:
            manifest, plugin_id = parse(str(row["document"])), int(row["id"])
            for what, part in (("hear", manifest.hear), ("follow", manifest.ticket)):
                if part is None or now - self.asked.get((what, plugin_id), 0.0) < part.every - 0.1:
                    continue
                self.asked[what, plugin_id] = now
                self._start(what, plugin_id, self._hear if what == "hear" else self._follow)
            stock = manifest.inventory
            if stock is not None and inventory.due(row, stock.every, now):
                self._start("stock", plugin_id, self._stock)

    def _start(self, what: str, plugin_id: int, work: Callable[[int], Awaitable[None]]) -> None:
        if (what, plugin_id) not in self.working:
            self.working[what, plugin_id] = asyncio.ensure_future(self._safely(work, plugin_id))

    async def _safely(self, work: Callable[[int], Awaitable[None]], plugin_id: int) -> None:
        try:
            await work(plugin_id)
        except STORAGE_ERRORS as exc:  # the next look starts it again; what is owed still is
            log.warning("plugin %s: the database went away (%s)", plugin_id, exc)

    async def stop(self) -> None:
        for task in self.working.values():
            task.cancel()
        await asyncio.gather(*self.working.values(), return_exceptions=True)
        self.working.clear()

    async def _hear(self, plugin_id: int) -> None:
        await self._ask(hear_once, plugin_id)

    async def _follow(self, plugin_id: int) -> None:
        await self._ask(tickets.follow_once, plugin_id)

    async def _stock(self, plugin_id: int) -> None:
        await self._ask(inventory.read_once, plugin_id)

    async def _ask(self, read: Callable[[Store, int], Awaitable[int]], plugin_id: int) -> None:
        """Read the other side once; a plugin at fault waits."""
        try:
            await read(self.store, plugin_id)
        except NotTrustedError:
            return
        except CallError as exc:
            await self._at_fault(plugin_id, exc)

    async def _tell(self, plugin_id: int) -> None:
        """Tell the plugin what it is owed, in order, until there is no more or it fails."""
        while (pace := await self.tell_next(plugin_id, time.time())) is not None:
            await asyncio.sleep(pace)

    async def tell_next(self, plugin_id: int, now: float) -> float | None:
        """Take the next step of the oldest thing owed: the seconds to wait before the one after,
        or None to stop. The plugin is read again each time, so one switched off or changed is
        obeyed."""
        store = self.store
        async with store.reading():
            row = await store.plugin_live(plugin_id)
            owed = await store.outbox_next(plugin_id)
            if row is None or owed is None:
                return None
            sid = owed["situation_id"]
            case = None if sid is None else await store.noc_case(int(sid))
            open_now = await store.customer_open_cases(int(row["organization_id"]))
            address = await console_address(store)
        stale = _stale(owed, "" if case is None else str(case["status"]), now)
        if stale is not None:
            return await self._ended(owed, *stale)
        try:
            plugin = live.opened(row)
        except NotTrustedError:
            return None
        except CallError as exc:
            await self._at_fault(plugin_id, exc)
            return None
        base = {} if case is None else values.of_case(case, row, address)
        given = _Given(plugin, owed, {**base, "cases.list": values.open_cases(open_now)})
        asked = bool(given.kept) or owed["step"] or "ticket.asked" in owed["events"]
        if case is not None and not asked and not plugin.wants(given.more("", None)):
            return await self._ended(owed, None, "")
        chosen = given.chosen(case)
        if chosen is None:
            return await self._ended(owed, "done" if given.did else None, "")
        return await self._step(given, *chosen, case)

    async def _step(
        self, given: _Given, event: str, rules: tuple[Rule, ...], case: Mapping[str, Any] | None
    ) -> float | None:
        """The next rule that holds, and what it did."""
        store, owed, plugin = self.store, given.owed, given.plugin
        plugin_id, more = int(owed["plugin_id"]), given.more(event, case)
        step = next(i for i in range(owed["step"], len(rules)) if plugin.fires(rules[i], more))
        try:
            _taken, saved = await asyncio.to_thread(plugin.do, rules[step], more)
        except CallError as exc:
            if not exc.again:
                await self._ended(owed, "failed", str(exc))
                return plugin.manifest.pace
            async with store.lock:
                back = _again_from(plugin, rules, step, int(owed["step"]))
                await store.outbox_tried(int(owed["id"]), str(exc), back)
                await store.commit()
            await self._at_fault(plugin_id, exc)
            return None
        now = time.time()
        async with store.lock:
            did = ", ".join(dict.fromkeys([*given.did, rules[step].do]))
            await store.outbox_step(int(owed["id"]), event, step + 1, did)
            if saved and owed["situation_id"] is not None:
                sid = int(owed["situation_id"])
                await tickets.remember(store, plugin, plugin_id, sid, saved, more, now)
            await store.plugin_did_well(plugin_id, now)
            await store.commit()
        return plugin.manifest.pace

    async def _ended(self, owed: Mapping[str, Any], status: str | None, detail: str) -> float:
        """Set aside with ``status``; None when there was nothing to do, which leaves no trace."""
        async with self.store.lock:
            await self.store.outbox_ended(int(owed["id"]), status, detail, time.time())
            await self.store.commit()
        return 0.0

    async def _at_fault(self, plugin_id: int, error: CallError) -> None:
        """The plugin waits, with its reason on its screen; or takes the address it was given."""
        store, now = self.store, time.time()
        async with store.lock:
            row = await store.plugin(plugin_id)
            if row is not None and error.moved:
                config = {**row["config"], **error.moved}
                await store.plugin_moved(plugin_id, int(row["version"]), config)
            elif row is not None:
                wait = backoff(int(row["failures"]))
                if error.after is not None:
                    wait = min(max(error.after, 1.0), ASKED_MAX_S)
                await store.plugin_failed(plugin_id, str(error), now, now + wait)
            await store.commit()
        log.warning("plugin %s: %s", plugin_id, error)


async def plugin_loop(store: Store) -> None:
    """The supervised loop (a crash is the supervisor's to count and restart)."""
    courier, swept = Courier(store), 0.0
    try:
        while True:
            now = time.time()
            await take_in(store, now)
            await courier.look(now)
            if now - swept > SWEEP_EVERY_S:
                async with store.lock:
                    await store.outbox_prune(now - HISTORY_S, 5000)
                    await store.commit()
                swept = now
            await asyncio.sleep(LOOK_EVERY_S)
    finally:
        with contextlib.suppress(Exception):
            await courier.stop()

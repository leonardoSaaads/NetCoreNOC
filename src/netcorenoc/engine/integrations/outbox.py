"""The outbox's loop: what changed becomes notices, and the notices are sent (ADR #579).

Every couple of seconds, on the leader:

1. **Taken in** (:func:`take_in`): what changed on the cases, and the cases nobody took in time,
   become one row in the outbox for each notice owed, in the transaction that marks them read. A
   crash before it leaves them unread; a crash after leaves them owed.
2. **Sent** (:class:`Courier`): each destination has its own worker, so one that does not answer
   holds back nobody else. It sends in the order things happened, one at a time, at the pace the
   other side publishes.

**A destination at fault waits; a notice at fault is given up on.** No answer, a limit or a revoked
token stop the destination: what it is owed waits and is tried again, after what the other side
asked for or :func:`backoff`. A notice the other side will never accept is set aside with its
reason, and the next one goes.

**Told at least once.** The answer is recorded after it arrives, so a process that stops between the
two sends that notice again. PagerDuty and a webhook's receiver recognise it by its key; a chat
shows it twice. The other choice, recording first, is a night nobody was called.

**Nothing stale is told.** A notice about a case that ended while it waited is skipped, and so are
"nobody took it" once somebody has, and the end of a case nobody was told about. After a day a
notice is given up on.

The network is never touched under ``store.lock``.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import random
import time
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from netcorenoc.crosscutting.mailing import mail
from netcorenoc.crosscutting.sealing import secretbox
from netcorenoc.crosscutting.sealing.vault import VaultError
from netcorenoc.engine.integrations import fanout, notice
from netcorenoc.engine.integrations.catalogue import KINDS, binding
from netcorenoc.engine.integrations.model import Connection, SendError, Sent
from netcorenoc.engine.noc.kpi import TAKE_TARGET_S
from netcorenoc.store import STORAGE_ERRORS

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = [
    "KEEP_S",
    "LOOK_EVERY_S",
    "Courier",
    "backoff",
    "console_address",
    "opened",
    "outbox_loop",
    "take_in",
]

log = logging.getLogger(__name__)

LOOK_EVERY_S = 2.0
#: Changes, and late cases, read at once.
PER_PASS = 200
#: A case late for longer than this when it is first seen late is old news.
LATE_NEWS_S = 3600.0
#: A notice not taken in a day is given up on.
KEEP_S = 86_400.0
#: How long the history of what was sent is kept, and how often it is swept.
HISTORY_S = 30 * 86_400.0
SWEEP_EVERY_S = 3600.0
#: The first wait after a failure, and the longest: a pager is worth trying every few minutes.
RETRY_S, RETRY_MAX_S = 5.0, 300.0
#: The longest a destination is believed when it says how long to wait.
ASKED_MAX_S = 3600.0


def backoff(failures: int) -> float:
    """Seconds until the next attempt: twice as long each time, never at the same instant."""
    wait = min(RETRY_S * 2.0 ** min(failures, 10), RETRY_MAX_S)
    return wait * random.uniform(0.8, 1.2)  # nosec B311 - spread, not a secret


async def console_address(store: Store) -> str:
    """The console's address as people reach it: the one set for email, else for single sign-on."""
    address = mail.from_document(await store.get_meta(mail.META_KEY)).public_url
    return (address or (await store.sso_config()).public_url).rstrip("/")


async def take_in(store: Store, now: float) -> int:
    """What changed since the last look, into the outbox; how many notices it made."""
    async with store.reading():
        on = await store.integrations(enabled=True)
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


def opened(integration: Mapping[str, Any]) -> Connection:
    """A stored destination with its secret opened, for one request."""
    ref, kind = str(integration["ref"]), str(integration["kind"])
    secrets = secretbox.current().open(binding(ref, kind), str(integration["sealed"]))
    return Connection(ref, integration["config"], secrets)


def _stale(owed: Mapping[str, Any], status: str, now: float) -> tuple[str, str] | None:
    """How a notice that should not be sent any more ends, and why; None while it should."""
    if now - owed["created_at"] > KEEP_S:
        return "failed", f"not taken in a day: {owed['detail'] or 'it was switched off'}"
    if not owed["loud"] and owed["thread"] is None:
        return "skipped", "there is no message to bring up to date"
    if not owed["loud"] and owed["followed"]:
        return "skipped", "a newer one follows"
    if status in notice.OVER and owed["event"] != "resolved" and owed["loud"]:
        return "skipped", "the case was over before it could be sent"
    if owed["event"] == "late" and status != "queue":
        return "skipped", "somebody took it before it could be sent"
    if owed["event"] == "resolved" and owed["thread"] is None and owed["missed"]:
        return "skipped", "nobody here had been told about the case"
    return None


class Courier:
    """One worker for each destination that has something waiting."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.working: dict[int, asyncio.Task[None]] = {}

    async def look(self, now: float) -> None:
        """Start a worker for each destination that is due and has none."""
        for done in [i for i, task in self.working.items() if task.done()]:
            task = self.working.pop(done)
            if not task.cancelled() and (exc := task.exception()) is not None:
                log.error("integration %s: its worker stopped", done, exc_info=exc)
        async with self.store.reading():
            due = await self.store.outbox_due(now)
        for integration_id in due:
            if integration_id not in self.working:
                self.working[integration_id] = asyncio.create_task(self._serve(integration_id))

    async def stop(self) -> None:
        for task in self.working.values():
            task.cancel()
        await asyncio.gather(*self.working.values(), return_exceptions=True)
        self.working.clear()

    async def _serve(self, integration_id: int) -> None:
        """Send what the destination is owed, in order, until there is no more or it fails."""
        try:
            while (pace := await self.send_next(integration_id, time.time())) is not None:
                await asyncio.sleep(pace)
        except STORAGE_ERRORS as exc:  # the next look starts it again; the notice is still owed
            log.warning("integration %s: the database went away (%s)", integration_id, exc)

    async def send_next(self, integration_id: int, now: float) -> float | None:
        """Send the oldest notice owed: the seconds to wait before the next, or None to stop.
        The destination is read again each time, so one switched off or changed is obeyed."""
        store = self.store
        async with store.reading():
            integration = await store.integration(integration_id)
            owed = await store.outbox_next(integration_id)
            case = None if owed is None else await store.noc_case(int(owed["situation_id"]))
            base = await console_address(store)
        if integration is None or not integration["enabled"] or owed is None or case is None:
            return None
        if (stale := _stale(owed, str(case["status"]), now)) is not None:
            async with store.lock:
                await store.outbox_ended(int(owed["id"]), *stale, now)
                await store.commit()
            return 0.0
        kind = KINDS[integration["kind"]]
        try:
            connection = opened(integration)
            told = notice.compose(owed, case, bool(integration["names"]), base)
            sent = await asyncio.to_thread(kind.send, connection, told)
        except VaultError as exc:
            await self._failed(integration, owed, SendError(f"its secret does not open: {exc}"))
            return None
        except SendError as exc:
            await self._failed(integration, owed, exc)
            return None if exc.again else kind.pace_s
        await self._sent(integration, owed, sent)
        return kind.pace_s

    async def _sent(
        self, integration: Mapping[str, Any], owed: Mapping[str, Any], sent: Sent
    ) -> None:
        store, iid, now = self.store, int(integration["id"]), time.time()
        async with store.lock:
            await store.outbox_ended(int(owed["id"]), "sent", "", now)
            if sent.thread is not None:
                await store.thread_kept(iid, int(owed["situation_id"]), sent.thread, now)
            if sent.config is not None:
                await store.integration_moved(iid, int(integration["version"]), sent.config)
            await store.integration_did_well(iid, now)
            await store.commit()

    async def _failed(
        self, integration: Mapping[str, Any], owed: Mapping[str, Any], error: SendError
    ) -> None:
        store, iid, now, text = self.store, int(integration["id"]), time.time(), str(error)
        async with store.lock:
            if error.again:
                wait = backoff(int(integration["failures"]))
                if error.after is not None:
                    wait = min(max(error.after, 1.0), ASKED_MAX_S)
                await store.outbox_tried(int(owed["id"]), text)
                await store.integration_failed(iid, text, now, now + wait)
            else:
                await store.outbox_ended(int(owed["id"]), "failed", text, now)
            await store.commit()
        log.warning("integration %s (%s): %s", iid, integration["kind"], text)


async def outbox_loop(store: Store) -> None:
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

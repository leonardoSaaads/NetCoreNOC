"""The leader's own watch: its heartbeat row, and the step-down (ADR #542).

Split from `takeover.py`, which keeps the standby's wait and the leader's start: a step-down — the
process exits, its orchestrator restarts it as a standby — when it has lost the instance lock to
another appliance, or has not reached the database for ``watchdog_s``. A partitioned pod must not
keep receiving traps nobody will classify, nor keep acting on cases.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from typing import Any

from netcorenoc import __version__
from netcorenoc.engine.operate.takeover import INSTANCE, StepDownError
from netcorenoc.store import OPEN_ERRORS, STORAGE_ERRORS, Store, StoreRefusedError

__all__ = ["FORGET_AFTER_S", "HEARTBEAT_S", "Leader"]

log = logging.getLogger("netcorenoc")

#: The leader: its heartbeat, and how long an instance may go unseen before its row is removed.
HEARTBEAT_S = 5.0
FORGET_AFTER_S = 3600.0


class Leader:
    """The leader's own watch: its heartbeat row, and the step-down.

    Two separate beats, so that neither waits on the other: a **ping** on a reader — the watchdog's
    evidence that the database is reachable, which must not wait for ``store.lock`` (a long
    maintenance pass holds it, and is no partition) — and the **row** on the writer, under the lock,
    whose failure also tells the store to reconnect and so to find out whether it still leads."""

    def __init__(self, store: Store, watchdog_s: float) -> None:
        self.store, self.watchdog_s = store, watchdog_s
        self.last_ok = time.monotonic()
        self._tasks: dict[str, asyncio.Task[None]] = {}

    def fresh(self) -> bool:
        """Whether the database answered lately: only then may this leader relabel a pod."""
        return time.monotonic() - self.last_ok < 3 * HEARTBEAT_S

    async def ping(self) -> None:
        with contextlib.suppress(*OPEN_ERRORS):  # unreachable: `last_ok` ages, that is all
            async with self.store.reading():
                if not await self.store.in_recovery():
                    self.last_ok = time.monotonic()

    async def row(self) -> None:
        since = self.store.led_since or time.time()
        try:
            async with self.store.lock:
                await self.store.report_instance(INSTANCE, "leader", since, __version__)
                await self.store.forget_instances(FORGET_AFTER_S, INSTANCE)
                await self.store.commit()
        except OPEN_ERRORS as exc:
            async with self.store.lock:
                with contextlib.suppress(*STORAGE_ERRORS):
                    await self.store.rollback()  # reconnects; raises if the lock went meanwhile
            if not isinstance(exc, STORAGE_ERRORS):
                log.warning("leader heartbeat refused: %s", exc)

    def _reason(self) -> str | None:
        beat = self._tasks.get("row")
        if self.store.instance_lost or (
            beat is not None
            and beat.done()
            and not beat.cancelled()
            and isinstance(beat.exception(), StoreRefusedError)
        ):
            return "another NetCoreNOC took the schema's instance lock: stepping down to standby"
        silent = time.monotonic() - self.last_ok
        if self.watchdog_s and silent > self.watchdog_s:
            return (
                f"the database has not been reached for {silent:.0f} s (NETCORENOC_WATCHDOG_S="
                f"{self.watchdog_s:g}): stepping down so that this process stops receiving traps"
            )
        return None

    async def watch(self) -> None:
        """Every second: lost, or silent too long? Then raise; the runner stops everything."""
        next_beat = 0.0
        try:
            while True:
                if (reason := self._reason()) is not None:
                    self.store.instance_lost = True  # nothing more is written or waited for
                    raise StepDownError(reason)
                if time.monotonic() >= next_beat:
                    next_beat = time.monotonic() + HEARTBEAT_S
                    for name, beat in (("ping", self.ping), ("row", self.row)):
                        task = self._tasks.get(name)
                        if task is None or task.done():
                            self._tasks[name] = asyncio.create_task(beat())
                await asyncio.sleep(1.0)
        finally:
            for task in self._tasks.values():
                task.cancel()

    def status(self) -> dict[str, Any]:
        """What Settings → Availability shows of this process."""
        return {
            "name": INSTANCE,
            "since": self.store.led_since,
            "watchdog_s": self.watchdog_s,
            "db_seen_s": round(time.monotonic() - self.last_ok, 1),
        }

"""The operational retention sweep, a batch at a time, each its own transaction (ADR #545).

It used to be one transaction inside the maintenance pass: a statement per table over everything
past the retention bound, under the store's lock. After a long stop, an import or a shorter
retention, that was millions of rows in one go — the lock held, so the ingest path waited behind it,
and statements that may legitimately run for minutes, so the writer could carry no timeout and a
frozen primary needed a guard of its own (ADR #540).

Now each batch deletes at most `retention.PRUNE_BATCH` rows a statement, under the lock only for
that batch, inside ``SET LOCAL statement_timeout`` (`STATEMENT_TIMEOUT_MS`). A batch that times out
is rolled back and the next one is half the size. A pass stops after `BUDGET_S` and the next
maintenance tick goes on from where it stopped, so a backlog drains over minutes without ever
holding the lock for more than a batch.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

import asyncpg

from netcorenoc.store.upkeep.retention import PRUNE_BATCH, PruneCursor

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["BUDGET_S", "PRUNE_EVERY_TICKS", "STATEMENT_TIMEOUT_MS", "Pruner"]

log = logging.getLogger("netcorenoc")

#: The sweep runs every this many maintenance ticks: once a minute.
PRUNE_EVERY_TICKS = 12
#: How long one maintenance tick may spend on the sweep before it leaves the rest to the next.
BUDGET_S = 5.0
#: A batch's statements are cancelled after this long: a batch is meant to take milliseconds.
STATEMENT_TIMEOUT_MS = 5_000


@dataclass
class Pruner:
    """The sweep's state between maintenance ticks: where it got to and how big a batch is."""

    batch: int = PRUNE_BATCH
    cursor: PruneCursor = field(default_factory=PruneCursor)
    #: Rows collected by the sweep under way, by kind (situations, alarms, ...).
    counted: dict[str, int] = field(default_factory=dict)

    async def run(
        self, store: Store, now: float, retention_s: float, *, budget_s: float = BUDGET_S
    ) -> bool:
        """Sweep until done or out of budget — at least one batch a pass; True once a whole sweep
        has finished."""
        started = time.monotonic()
        cutoff = now - retention_s
        while not self.cursor.done:
            before = replace(self.cursor)  # a batch rolled back is walked again
            async with store.lock:
                try:
                    await store.limit_statements(STATEMENT_TIMEOUT_MS)
                    got = await store.prune_batch(cutoff, self.cursor, self.batch)
                    await store.commit()
                except asyncpg.exceptions.QueryCanceledError:
                    self.cursor = before
                    await store.rollback()
                    self.batch = max(1, self.batch // 2)
                    log.warning("retention: a batch took too long; the next is %d", self.batch)
                    got = {}
                except BaseException:
                    self.cursor = before
                    with contextlib.suppress(Exception):
                        await store.rollback()
                    raise
            for name, n in got.items():
                self.counted[name] = self.counted.get(name, 0) + n
            if time.monotonic() - started > budget_s and not self.cursor.done:
                return False
            await asyncio.sleep(0)  # the ingest path takes the lock between two batches
        if any(self.counted.values()):
            done = ", ".join(f"{n} {kind}" for kind, n in self.counted.items() if n)
            log.info("retention: collected %s", done)
        self.cursor, self.counted = PruneCursor(), {}
        return True

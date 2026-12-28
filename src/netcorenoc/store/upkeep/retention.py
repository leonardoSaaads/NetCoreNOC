"""Bounded growth: drop old cleared alarms, closed situations, and quarantine.

**This is OPERATIONAL retention, and a human label is not operational data.** Nothing here may
delete a `feedback` row; that is F44, and §4 of `../../../docs/security/SECURITY-REVIEW-0.8.1.md`
records why the line that used to was correct when it was written and wrong by the time v0.8.0
shipped. The tiers that *do* govern a label are `capture.RetentionPolicy`'s, and only those.
"""

from __future__ import annotations

from dataclasses import dataclass

from netcorenoc.store.core.base import StoreBase
from netcorenoc.store.network import syslog

__all__ = ["PRUNE_BATCH", "PRUNE_STEPS", "PruneCursor", "RetentionMixin"]

#: ADR #545: at most this many rows a statement — the situations a batch walks, the alarms or the
#: quarantined packets it deletes — so no statement of the sweep runs long.
PRUNE_BATCH = 1000
#: The sweep's steps, in order: a situation's alarms go free only once its links are gone.
PRUNE_STEPS = (
    "situations",
    "alarms",
    "early_clears",
    "quarantine",
    "notifications",
    "syslog",
    "syslog_most",
)


@dataclass
class PruneCursor:
    """Where a sweep run batch by batch has got to: the step, and the last situation walked."""

    step: int = 0
    after: int = 0

    @property
    def done(self) -> bool:
        return self.step >= len(PRUNE_STEPS)


class RetentionMixin(StoreBase):
    async def prune(self, now: float, retention_s: float) -> dict[str, int]:
        """Bounded growth: drop old cleared alarms, closed situations, and quarantine.

        **F44 (v0.8.1): this does not delete `feedback`, and the omission is deliberate.**

        Until v0.8.0 a `feedback` row was a transient learning signal — applied by
        `learn.penalize()` at click time and then genuinely disposable — so deleting it with its
        situation was right. v0.8.0 made that row **the dataset's label** and did not revisit the
        line that deleted it, so in a default deployment every human verdict died
        `NETCORENOC_RETENTION_DAYS` (7.0) after its situation closed while the `dataset_pair`
        features it justified survived, because `dataset_pair` deliberately carries no foreign key
        to `alarm` or `situation`. Silent, asymmetric, and it emptied the one asset that cannot be
        recomputed, re-derived, or asked for again.

        **Why the labelled situation ROW is retained too, rather than left dangling.**
        `feedback.situation_id` is `NOT NULL REFERENCES situation (id)` with **no `ON DELETE`
        action** (`0031_postgresql.sql`), and PostgreSQL always enforces it. Deleting the situation
        out from under a surviving label does not produce a dangling reference — the database
        refuses it, and this whole sweep would raise on every pass. So a situation carrying a label
        keeps its one row, and **only that row**: its `situation_alarm` and `link` rows are
        collected here exactly as before, and the alarms behind them become collectable in the same
        pass. Bounded by the label count, which is the rarest event in the system. DECISIONS #109.

        The retained shell is collected by an ordinary later pass once the **audit sweep**
        (`capture.prune`, via :meth:`prune_dataset_audit`) removes its label — the one background
        path that may.
        """
        cursor, counts = PruneCursor(), dict.fromkeys(("situations", "alarms", "quarantine"), 0)
        while not cursor.done:  # in the caller's transaction; the appliance commits each batch
            for name, n in (await self.prune_batch(now - retention_s, cursor)).items():
                counts[name] = counts.get(name, 0) + n
        for name in ("early_clears", "notifications", "syslog", "syslog_most"):
            counts.pop(name, None)
        return counts

    async def limit_statements(self, ms: int) -> None:
        """Cancel any statement of the transaction under way that runs longer than ``ms``."""
        await self.conn.execute(f"SET LOCAL statement_timeout = {int(ms)}")

    async def prune_batch(
        self, cutoff: float, cursor: PruneCursor, limit: int = PRUNE_BATCH
    ) -> dict[str, int]:
        """One batch of :meth:`prune`: at most ``limit`` rows a statement, the cursor moved on
        (ADR #545). The caller commits; `engine/operate/pruning.py` does, batch by batch."""
        step = PRUNE_STEPS[cursor.step]
        if step == "situations":
            return {"situations": await self._prune_situations(cutoff, cursor, limit)}
        if step == "syslog_most":  # ADR #606: a broker's newest lines, however long the retention
            gone = await syslog.overflow(self.conn, limit)
            cursor.step += gone < limit
            return {step: gone}
        statement = {
            "alarms": "DELETE FROM alarm WHERE id IN (SELECT a.id FROM alarm a "
            "WHERE a.status='cleared' AND a.last_seen < ? AND NOT EXISTS "
            "(SELECT 1 FROM situation_alarm sa WHERE sa.alarm_id = a.id) LIMIT ?)",
            # ADR #542: a clear that ended no alarm, kept for a raise arriving late; as long as
            # alarms. No key of its own: the row's address names it.
            "early_clears": "DELETE FROM alarm_early_clear WHERE ctid = ANY(ARRAY("
            "SELECT ctid FROM alarm_early_clear WHERE cleared_at < ? LIMIT ?))",
            "quarantine": "DELETE FROM quarantine WHERE id IN "
            "(SELECT id FROM quarantine WHERE received_at < ? LIMIT ?)",
            # ADR #589: a mention is kept by its case; what the bell held of it goes once read, or
            # once it is too old for the bell to show (`store/noc/feed.py`).
            "notifications": "DELETE FROM noc_notification WHERE id IN "
            "(SELECT id FROM noc_notification "
            "WHERE COALESCE(read_at, created_at + interval '14 days') < ? LIMIT ?)",
            "syslog": "DELETE FROM syslog_line WHERE id IN "
            "(SELECT id FROM syslog_line WHERE last_at < ? ORDER BY last_at LIMIT ?)",
        }[step]
        cur = await self.conn.execute(statement, (cutoff, limit))
        if cur.rowcount < limit:
            cursor.step += 1
        return {step: cur.rowcount}

    async def _prune_situations(self, cutoff: float, cursor: PruneCursor, limit: int) -> int:
        """The next ``limit`` resolved situations past the cursor: their alarms' membership and
        links collected, and each one that holds no label, gesture or case deleted."""
        # v0.16.0: `closed` and `merged` were two `status` values and are now one — `resolved`,
        # with the reason in `resolution`. The set this sweep collects is unchanged: everything
        # that has left. ADR #545: walked by id, so the shells kept below are passed, not re-read.
        cur = await self.conn.execute(
            "SELECT id FROM situation WHERE status='resolved' AND closed_at < ? AND id > ? "
            "ORDER BY id LIMIT ?",
            (cutoff, cursor.after, limit),
        )
        ids = [int(r[0]) for r in await cur.fetchall()]
        if len(ids) < limit:
            cursor.step += 1
        if not ids:
            return 0
        cursor.after = ids[-1]
        await self.conn.execute("DELETE FROM situation_alarm WHERE situation_id = ANY(?)", (ids,))
        await self.conn.execute("DELETE FROM link WHERE situation_id = ANY(?)", (ids,))
        # No `DELETE FROM feedback` here. See `prune`'s docstring: that line was F44.
        #
        # **v0.16.0 adds the second shell-retaining reason, for F44's reason exactly.**
        # `situation_event` is the append-only record of every operator gesture and it carries
        # no foreign key, precisely so history outlives its subject — but an event whose
        # `situation_id` names a row this sweep deleted is an event nothing can join. So a
        # situation carrying an event keeps its one row, like a situation carrying a label, and
        # both shells are collected by the ordinary later pass once the **audit sweep**
        # (`prune_dataset_audit`) has removed what was holding them.
        # ADR #459: a situation the NOC worked keeps its row too — its case, cycles and feed are
        # the NOC's record, and they are keyed by it.
        cur = await self.conn.execute(
            "DELETE FROM situation s WHERE s.id = ANY(?) "
            "AND NOT EXISTS (SELECT 1 FROM feedback f WHERE f.situation_id = s.id) "
            "AND NOT EXISTS (SELECT 1 FROM situation_event e WHERE e.situation_id = s.id) "
            "AND NOT EXISTS (SELECT 1 FROM noc_case c WHERE c.situation_id = s.id)",
            (ids,),
        )
        # The count is what was actually collected, not what was eligible: a labelled
        # situation is retained, and reporting it as pruned would misdescribe the sweep.
        return int(cur.rowcount)

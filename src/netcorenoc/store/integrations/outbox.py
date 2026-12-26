"""The outbox: what changed, the notices owed for it, and how each ended (ADR #579).

Storage only. `engine/integrations/fanout.py` decides who hears what and
`engine/integrations/outbox.py` sends it.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from typing import Any

from netcorenoc.store.core.base import StoreBase

_CUSTOMER = (
    "(SELECT b.organization_id FROM situation s JOIN broker b ON b.id = s.broker_id "
    "WHERE s.id = {row}.situation_id) AS customer_id"
)


class OutboxMixin(StoreBase):
    # -- what changed --------------------------------------------------------------------------

    async def case_changes(self, limit: int) -> list[dict[str, Any]]:
        """The changes not told yet, oldest first. One writer commits them, so none can appear
        behind one already read."""
        cur = await self.conn.execute(
            "SELECT h.id, h.situation_id, h.was_status, h.status, h.was_priority, h.priority, "
            f"h.to_people, h.owner_name, h.at, {_CUSTOMER.format(row='h')} "  # nosec B608
            "FROM noc_case_change h ORDER BY h.id LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def case_changes_read(self, upto: int) -> None:
        """Those up to and including ``upto`` are in the outbox."""
        await self.conn.execute("DELETE FROM noc_case_change WHERE id <= ?", (upto,))

    async def cases_late(
        self, targets: Mapping[str, float], now: float, since: float, limit: int
    ) -> list[dict[str, Any]]:
        """The entries into the queue nobody took within ``targets`` (seconds, by priority), late
        since ``since`` at the earliest, with the destinations already told of each."""
        cur = await self.conn.execute(
            "SELECT late.id, late.situation_id, late.priority, late.target_s, late.late_at, "
            f"{_CUSTOMER.format(row='late')}, "  # nosec B608 - literals
            "ARRAY(SELECT d.integration_id FROM integration_delivery d "
            "WHERE d.key = 'late:' || late.id) AS told "
            "FROM (SELECT y.id, y.situation_id, y.priority, t.target_s, "
            "y.entered_at + t.target_s * interval '1 second' AS late_at "
            "FROM noc_case_cycle y JOIN noc_case c ON c.situation_id = y.situation_id "
            "JOIN unnest(?::text[], ?::float8[]) AS t (priority, target_s) "
            "ON t.priority = y.priority "
            "WHERE y.taken_at IS NULL AND y.left_at IS NULL AND y.ended_at IS NULL "
            "AND c.status = 'queue') late "
            "WHERE late.late_at BETWEEN ? AND ? ORDER BY late.late_at LIMIT ?",
            (list(targets), list(targets.values()), since, now, limit),
        )
        return [dict(r) for r in await cur.fetchall()]

    # -- the outbox ----------------------------------------------------------------------------

    async def outbox_add(self, owed: Iterable[Any], now: float) -> int:
        """Each notice once: one that is already there, or whose destination went, adds nothing."""
        added = 0
        for d in owed:
            cur = await self.conn.execute(
                "INSERT INTO integration_delivery (integration_id, situation_id, key, event, loud, "
                "facts, created_at) SELECT id, ?, ?, ?, ?, ?, ? FROM integration WHERE id = ? "
                "ON CONFLICT (integration_id, key) DO NOTHING",
                (d.situation_id, d.key, d.event, d.loud, d.facts, now, d.integration_id),
            )
            added += cur.rowcount
        return added

    async def outbox_due(self, now: float) -> list[int]:
        """The destinations with something waiting that may be tried now."""
        cur = await self.conn.execute(
            "SELECT i.id FROM integration i WHERE i.enabled AND (i.next_at IS NULL "
            "OR i.next_at <= ?) AND EXISTS (SELECT 1 FROM integration_delivery d "
            "WHERE d.integration_id = i.id AND d.status = 'waiting') ORDER BY i.id",
            (now,),
        )
        return [int(r[0]) for r in await cur.fetchall()]

    async def outbox_next(self, integration_id: int) -> dict[str, Any] | None:
        """The oldest notice a destination is owed, with the message it already has about that case
        and whether something newer waits behind it for the same case."""
        cur = await self.conn.execute(
            "SELECT d.id, d.situation_id, d.key, d.event, d.loud, d.facts, d.detail, "
            "d.created_at, t.ref AS thread, "
            "EXISTS (SELECT 1 FROM integration_delivery n WHERE n.integration_id = "
            "d.integration_id AND n.status = 'waiting' AND n.situation_id = d.situation_id "
            "AND n.id > d.id) AS followed, "
            "EXISTS (SELECT 1 FROM integration_delivery n WHERE n.integration_id = "
            "d.integration_id AND n.status IN ('skipped', 'failed') AND n.loud "
            "AND n.situation_id = d.situation_id AND n.id < d.id) AS missed "
            "FROM integration_delivery d LEFT JOIN integration_thread t "
            "ON t.integration_id = d.integration_id AND t.situation_id = d.situation_id "
            "WHERE d.integration_id = ? AND d.status = 'waiting' ORDER BY d.id LIMIT 1",
            (integration_id,),
        )
        row = await cur.fetchone()
        return None if row is None else {**dict(row), "facts": json.loads(row["facts"])}

    async def outbox_ended(self, delivery_id: int, status: str, detail: str, now: float) -> None:
        await self.conn.execute(
            "UPDATE integration_delivery SET status = ?, detail = ?, ended_at = ?, "
            "attempts = attempts + ? WHERE id = ? AND status = 'waiting'",
            (status, detail[:400], now, 0 if status == "skipped" else 1, delivery_id),
        )

    async def outbox_tried(self, delivery_id: int, detail: str) -> None:
        await self.conn.execute(
            "UPDATE integration_delivery SET attempts = attempts + 1, detail = ? WHERE id = ?",
            (detail[:400], delivery_id),
        )

    async def outbox_again(self, integration_id: int, delivery_id: int, now: float) -> bool:
        """A person asked for a notice that was given up on: it waits once more, as new."""
        cur = await self.conn.execute(
            "UPDATE integration_delivery SET status = 'waiting', detail = '', attempts = 0, "
            "ended_at = NULL, created_at = ? WHERE id = ? AND integration_id = ? "
            "AND status = 'failed' RETURNING id",
            (now, delivery_id, integration_id),
        )
        return await cur.fetchone() is not None

    async def thread_kept(
        self, integration_id: int, situation_id: int, ref: str, now: float
    ) -> None:
        """The message the destination has about the case."""
        await self.conn.execute(
            "INSERT INTO integration_thread (integration_id, situation_id, ref, updated_at) "
            "SELECT id, ?, ?, ? FROM integration WHERE id = ? "
            "ON CONFLICT (integration_id, situation_id) DO UPDATE SET ref = EXCLUDED.ref, "
            "updated_at = EXCLUDED.updated_at",
            (situation_id, ref, now, integration_id),
        )

    # -- what people read, and what is dropped -------------------------------------------------

    async def deliveries(self, integration_id: int, limit: int) -> list[dict[str, Any]]:
        """The last notices of a destination, newest first, without the silent updates."""
        cur = await self.conn.execute(
            "SELECT d.id, d.situation_id, d.event, d.status, d.attempts, d.detail, d.created_at, "
            "d.ended_at, "
            "COALESCE(NULLIF(c.title, ''), s.operator_name, s.model_name, s.derived_name) AS title "
            "FROM integration_delivery d JOIN noc_case c ON c.situation_id = d.situation_id "
            "JOIN situation s ON s.id = d.situation_id "
            "WHERE d.integration_id = ? AND d.loud ORDER BY d.id DESC LIMIT ?",
            (integration_id, limit),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def deliveries_waiting(self) -> dict[int, int]:
        """How many notices each destination is owed."""
        cur = await self.conn.execute(
            "SELECT integration_id, COUNT(*) AS n FROM integration_delivery "
            "WHERE status = 'waiting' AND loud GROUP BY integration_id"
        )
        return {int(r["integration_id"]): int(r["n"]) for r in await cur.fetchall()}

    async def outbox_prune(self, before: float, limit: int) -> int:
        """Drop what ended before ``before``, and the messages of cases closed by then."""
        cur = await self.conn.execute(
            "DELETE FROM integration_delivery WHERE id IN (SELECT id FROM integration_delivery "
            "WHERE status <> 'waiting' AND ended_at < ? LIMIT ?)",
            (before, limit),
        )
        dropped = int(cur.rowcount)
        cur = await self.conn.execute(
            "DELETE FROM integration_thread t USING noc_case c WHERE c.situation_id = "
            "t.situation_id AND c.status = 'closed' AND t.updated_at < ?",
            (before,),
        )
        return dropped + int(cur.rowcount)

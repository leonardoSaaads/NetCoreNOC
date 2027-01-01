"""The outbox: what happened on the cases, what each plugin is owed for it, and how that ended
(ADR #580).

Storage only. `engine/plugins/fanout.py` decides who is told what and `engine/plugins/outbox.py`
tells it. **Whose a case is** is one expression, :data:`~netcorenoc.store.noc.whose.WHOSE`, used
wherever a case is put beside a plugin: a case of two customers is told to neither's.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from typing import Any

from netcorenoc.store.core.base import StoreBase
from netcorenoc.store.noc.whose import NAMES, WHOSE


class OutboxMixin(StoreBase):
    async def _titled(self, rows: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
        """Each row with the ``title`` of its case: its own or, while nobody gave it one, what its
        situation is called (ADR #622)."""
        named = await self.called_by_root([dict(r) for r in rows])  # type: ignore[attr-defined]
        for row in named:
            name = row["title"] or row["situation_name"]
            row["title"] = name or (row["situation_id"] and f"Case {row['situation_id']}")
        return named  # type: ignore[no-any-return]

    # -- what happened -------------------------------------------------------------------------

    async def case_changes(self, limit: int) -> list[dict[str, Any]]:
        """What was not told yet, oldest first, each with whose case it is. One writer commits
        them, so none can appear behind one already read."""
        cur = await self.conn.execute(
            "SELECT h.id, h.situation_id, h.was_status, h.status, h.was_priority, h.priority, "
            "h.to_people, h.owner_name, h.at, h.post_id, p.body, p.author_ref, p.author_name, "
            f"p.author_kind, p.author_role, {WHOSE.format(case='h.situation_id')} "  # nosec B608
            "AS customer_id FROM noc_case_change h LEFT JOIN noc_case_post p ON p.id = h.post_id "
            "ORDER BY h.id LIMIT ?",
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
        since ``since`` at the earliest, with the plugins already told of each."""
        cur = await self.conn.execute(
            "SELECT late.id, late.situation_id, late.priority, late.target_s, late.late_at, "
            f"{WHOSE.format(case='late.situation_id')} AS customer_id, "  # nosec B608 - literals
            "ARRAY(SELECT d.plugin_id FROM plugin_delivery d "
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

    async def case_customer(self, situation_id: int) -> int | None:
        """The one customer of a case; None when it touches a second one's equipment."""
        cur = await self.conn.execute(
            f"SELECT {WHOSE.format(case='?::bigint')}",  # nosec B608 - literals
            (situation_id,),
        )
        row = await cur.fetchone()
        return None if row is None or row[0] is None else int(row[0])

    async def customer_open_cases(self, customer_id: int, limit: int = 300) -> list[dict[str, Any]]:
        """The cases of one customer that are not over, newest first."""
        cur = await self.conn.execute(
            f"SELECT c.situation_id, c.title, {NAMES}, c.status "  # nosec B608 - literals
            "FROM noc_case c JOIN situation s ON s.id = c.situation_id "
            "WHERE c.status NOT IN ('resolved', 'closed') "
            f"AND {WHOSE.format(case='c.situation_id')} = ? "
            "ORDER BY c.opened_at DESC, c.situation_id DESC LIMIT ?",
            (customer_id, limit),
        )
        return await self._titled(await cur.fetchall())

    # -- the outbox ----------------------------------------------------------------------------

    async def outbox_add(self, owed: Iterable[Any], now: float) -> int:
        """Each thing once, and **only to a plugin of the customer whose case it is**: the
        condition is in the statement, whatever the caller worked out."""
        added = 0
        for d in owed:
            cur = await self.conn.execute(
                "INSERT INTO plugin_delivery (plugin_id, situation_id, key, events, facts, "  # nosec
                "created_at) SELECT p.id, ?, ?, ?, ?, ? FROM plugin p WHERE p.id = ? "
                "AND (?::bigint IS NULL OR p.organization_id = "
                f"{WHOSE.format(case='?')}) ON CONFLICT (plugin_id, key) DO NOTHING",
                (
                    d.situation_id,
                    d.key,
                    list(d.events),
                    dict(d.facts),
                    now,
                    d.plugin_id,
                    d.situation_id,
                    d.situation_id,
                ),
            )
            added += cur.rowcount
        return added

    async def outbox_due(self, now: float) -> list[int]:
        """The plugins with something waiting that may be tried now."""
        cur = await self.conn.execute(
            "SELECT p.id FROM plugin p WHERE p.enabled AND p.trusted_digest = p.digest "
            "AND (p.next_at IS NULL OR p.next_at <= ?) AND EXISTS (SELECT 1 "
            "FROM plugin_delivery d WHERE d.plugin_id = p.id AND d.status = 'waiting') "
            "ORDER BY p.id",
            (now,),
        )
        return [int(r[0]) for r in await cur.fetchall()]

    async def outbox_next(self, plugin_id: int) -> dict[str, Any] | None:
        """The oldest thing a plugin is owed, with what it remembers of that case, whether
        something newer waits behind it, and whether nobody there was ever told about it."""
        cur = await self.conn.execute(
            "SELECT d.id, d.plugin_id, d.situation_id, d.key, d.events, d.facts, d.step, d.did, "
            "d.detail, d.created_at, "
            "EXISTS (SELECT 1 FROM plugin_delivery n WHERE n.plugin_id = d.plugin_id "
            "AND n.status = 'waiting' AND n.situation_id = d.situation_id AND n.id > d.id) "
            "AS followed, "
            "EXISTS (SELECT 1 FROM plugin_delivery n WHERE n.plugin_id = d.plugin_id "
            "AND n.status IN ('skipped', 'failed') AND n.situation_id = d.situation_id "
            "AND n.id < d.id) AND NOT EXISTS (SELECT 1 FROM plugin_delivery n "
            "WHERE n.plugin_id = d.plugin_id AND n.status = 'done' "
            "AND n.situation_id = d.situation_id AND n.id < d.id) AS missed "
            "FROM plugin_delivery d WHERE d.plugin_id = ? AND d.status = 'waiting' "
            "ORDER BY d.id LIMIT 1",
            (plugin_id,),
        )
        row = await cur.fetchone()
        if row is None:
            return None
        out = {**dict(row), "facts": json.loads(row["facts"]), "kept": {}}
        if row["situation_id"] is not None:
            out["kept"] = await self.plugin_kept(plugin_id, int(row["situation_id"]))
        return out

    async def plugin_kept(self, plugin_id: int, situation_id: int) -> dict[str, str]:
        raise NotImplementedError  # `PluginMixin`'s

    async def outbox_step(self, delivery_id: int, event: str, step: int, did: str) -> None:
        """One rule is behind it: ``event`` is what it was told as, ``did`` what was done."""
        await self.conn.execute(
            "UPDATE plugin_delivery SET events = ?, step = ?, did = ?, attempts = attempts + 1, "
            "detail = '' WHERE id = ?",
            ([event], step, did[:400], delivery_id),
        )

    async def outbox_ended(
        self, delivery_id: int, status: str | None, detail: str, now: float
    ) -> None:
        """How it ended; with no status there was nothing to do, and it leaves no trace."""
        if status is None:
            await self.conn.execute("DELETE FROM plugin_delivery WHERE id = ?", (delivery_id,))
            return
        await self.conn.execute(
            "UPDATE plugin_delivery SET status = ?, detail = ?, ended_at = ? "
            "WHERE id = ? AND status = 'waiting'",
            (status, detail[:400], now, delivery_id),
        )

    async def outbox_tried(self, delivery_id: int, detail: str, step: int) -> None:
        """It failed, for now: the next attempt goes on from ``step``."""
        await self.conn.execute(
            "UPDATE plugin_delivery SET attempts = attempts + 1, detail = ?, step = ? WHERE id = ?",
            (detail[:400], step, delivery_id),
        )

    async def outbox_again(self, plugin_id: int, delivery_id: int, now: float) -> bool:
        """A person asked for what was given up on: it waits once more, from where it stopped."""
        cur = await self.conn.execute(
            "UPDATE plugin_delivery SET status = 'waiting', detail = '', ended_at = NULL, "
            "created_at = ? WHERE id = ? AND plugin_id = ? AND status = 'failed' RETURNING id",
            (now, delivery_id, plugin_id),
        )
        return await cur.fetchone() is not None

    # -- what people read, and what is dropped -------------------------------------------------

    async def deliveries(self, plugin_id: int, limit: int) -> list[dict[str, Any]]:
        """The last things a plugin was told, newest first. A case that has met a second
        customer's equipment since is named to neither: by its number alone."""
        cur = await self.conn.execute(
            "SELECT d.id, d.situation_id, d.events[1] AS event, d.did, d.status, d.attempts, "
            f"d.detail, d.created_at, d.ended_at, c.title, {NAMES} "  # nosec B608 - literals
            "FROM plugin_delivery d JOIN plugin p ON p.id = d.plugin_id "
            "LEFT JOIN noc_case c ON c.situation_id = d.situation_id "
            "LEFT JOIN situation s ON s.id = d.situation_id "
            f"AND {WHOSE.format(case='d.situation_id')} = p.organization_id "
            "WHERE d.plugin_id = ? ORDER BY d.id DESC LIMIT ?",
            (plugin_id, limit),
        )
        return await self._titled(await cur.fetchall())

    async def deliveries_waiting(self, customer_id: int) -> dict[int, int]:
        """How many things each of a customer's plugins is owed."""
        cur = await self.conn.execute(
            "SELECT d.plugin_id, COUNT(*) AS n FROM plugin_delivery d JOIN plugin p "
            "ON p.id = d.plugin_id WHERE d.status = 'waiting' AND p.organization_id = ? "
            "GROUP BY d.plugin_id",
            (customer_id,),
        )
        return {int(r["plugin_id"]): int(r["n"]) for r in await cur.fetchall()}

    async def outbox_prune(self, before: float, limit: int) -> int:
        """Drop what ended before ``before``, and what was remembered of cases closed by then."""
        cur = await self.conn.execute(
            "DELETE FROM plugin_delivery WHERE id IN (SELECT id FROM plugin_delivery "
            "WHERE status <> 'waiting' AND ended_at < ? LIMIT ?)",
            (before, limit),
        )
        dropped = int(cur.rowcount)
        cur = await self.conn.execute(
            "DELETE FROM plugin_memo t USING noc_case c WHERE c.situation_id = t.situation_id "
            "AND c.status = 'closed' AND t.at < ?",
            (before,),
        )
        return dropped + int(cur.rowcount)

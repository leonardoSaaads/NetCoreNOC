"""A case's ticket in its customer's own desk (ADR #584).

Storage only; `engine/plugins/tickets.py` decides. **Every statement asks whose the case is**: a
ticket is written, read and shown only while the case is the plugin's customer's alone, the same
question the outbox asks (:data:`~netcorenoc.store.plugins.outbox.WHOSE`).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from netcorenoc.store.core.base import StoreBase
from netcorenoc.store.plugins.outbox import WHOSE


class TicketMixin(StoreBase):
    async def ticket_link(
        self, plugin_id: int, situation_id: int, ticket: str, name: str, url: str, now: float
    ) -> bool:
        """This is the case's ticket; False when it has one of this plugin already, or is not the
        plugin's customer's."""
        cur = await self.conn.execute(
            "INSERT INTO plugin_ticket (plugin_id, situation_id, ticket, name, url, linked_at) "
            "SELECT p.id, c.situation_id, ?, ?, ?, ? FROM plugin p, noc_case c "  # nosec B608
            "WHERE p.id = ? AND c.situation_id = ? AND p.organization_id = "
            f"{WHOSE.format(case='c.situation_id')} "
            "ON CONFLICT (plugin_id, situation_id) DO NOTHING RETURNING plugin_id",
            (ticket, name, url, now, plugin_id, situation_id),
        )
        return await cur.fetchone() is not None

    async def ticket_forget(self, plugin_id: int, situation_id: int) -> None:
        """The case's ticket is another one: this one goes, with all that was remembered of it."""
        for table in ("plugin_ticket", "plugin_memo"):
            await self.conn.execute(
                f"DELETE FROM {table} WHERE plugin_id = ? AND situation_id = ?",  # nosec B608
                (plugin_id, situation_id),
            )

    async def tickets_linked(self, plugin_id: int, limit: int) -> list[dict[str, Any]]:
        """The tickets of a plugin's customer's cases that are not closed, the one read longest ago
        first."""
        cur = await self.conn.execute(
            "SELECT t.situation_id, t.ticket, t.name, t.status, t.state, t.mark, "  # nosec B608
            "t.linked_at, t.seen_at FROM plugin_ticket t JOIN plugin p ON p.id = t.plugin_id "
            "JOIN noc_case c ON c.situation_id = t.situation_id "
            "WHERE t.plugin_id = ? AND c.status <> 'closed' AND p.organization_id = "
            f"{WHOSE.format(case='t.situation_id')} "
            "ORDER BY t.seen_at NULLS FIRST, t.situation_id LIMIT ?",
            (plugin_id, limit),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def ticket_seen(
        self,
        plugin_id: int,
        situation_id: int,
        ticket: str,
        *,
        status: str,
        state: str,
        mark: str,
        at: float,
    ) -> bool:
        """How it is there now; False when the case's ticket is another by now, or the case is no
        longer the plugin's customer's alone."""
        cur = await self.conn.execute(
            "UPDATE plugin_ticket t SET status = ?, state = ?, mark = ?, seen_at = ? "  # nosec B608
            "FROM plugin p WHERE p.id = t.plugin_id AND t.plugin_id = ? AND t.situation_id = ? "
            f"AND t.ticket = ? AND p.organization_id = {WHOSE.format(case='t.situation_id')} "
            "RETURNING t.plugin_id",
            (status, state, mark, at, plugin_id, situation_id, ticket),
        )
        return await cur.fetchone() is not None

    async def tickets_same(self, plugin_id: int, situations: Iterable[int], at: float) -> None:
        """These were read again and nothing on them changed."""
        await self.conn.execute(
            "UPDATE plugin_ticket SET seen_at = ? WHERE plugin_id = ? "
            "AND situation_id = ANY(?::bigint[])",
            (at, plugin_id, list(situations)),
        )

    async def case_tickets(self, situation_id: int) -> dict[int, dict[str, Any]]:
        """A case's tickets, by the plugin each is of."""
        cur = await self.conn.execute(
            "SELECT t.plugin_id, t.name, t.url, t.status, t.state, t.linked_at, "  # nosec B608
            "t.seen_at FROM plugin_ticket t JOIN plugin p ON p.id = t.plugin_id "
            "WHERE t.situation_id = ? "
            f"AND p.organization_id = {WHOSE.format(case='t.situation_id')}",
            (situation_id,),
        )
        return {int(r["plugin_id"]): dict(r) for r in await cur.fetchall()}

    async def tickets_asked(self, situation_id: int) -> dict[int, dict[str, Any]]:
        """How the last ticket somebody asked for on a case is going, by plugin."""
        cur = await self.conn.execute(
            "SELECT DISTINCT ON (d.plugin_id) d.plugin_id, d.status, d.detail "
            "FROM plugin_delivery d WHERE d.situation_id = ? AND d.events[1] = 'ticket.asked' "
            "ORDER BY d.plugin_id, d.id DESC",
            (situation_id,),
        )
        return {int(r["plugin_id"]): dict(r) for r in await cur.fetchall()}

    async def posts_by(self, situation_id: int, refs: Iterable[str]) -> set[str]:
        """Which of these authors have a post on the case: what was read before."""
        cur = await self.conn.execute(
            "SELECT DISTINCT author_ref FROM noc_case_post WHERE situation_id = ? "
            "AND author_ref = ANY(?::text[])",
            (situation_id, list(refs)),
        )
        return {str(r[0]) for r in await cur.fetchall()}

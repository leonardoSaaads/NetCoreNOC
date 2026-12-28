"""Whether each element answers when it is asked (ADR #605)."""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any

from netcorenoc.store.core.base import StoreBase

__all__ = ["STATES", "ReachMixin"]

STATES = ("answering", "silent", "never", "off")


def _reach(row: dict[str, Any]) -> dict[str, Any]:
    asked = row["watched"] and json.loads(row["policy"] or "{}").get("on", True)
    if not asked:
        state = "off"
    elif not row["via"]:
        state = "never"
    else:
        state = "answering" if row["silent_since"] is None else "silent"
    return {
        "state": state,
        "via": row["via"] or None,
        "latency_ms": row["latency_ms"],
        "answered_at": row["answered_at"],
        "silent_since": row["silent_since"] if state == "silent" else None,
    }


class ReachMixin(StoreBase):
    async def reach_elements(self) -> list[dict[str, Any]]:
        """Every element that is asked: in a broker that is on, and nobody said not to."""
        cur = await self.conn.execute(
            "SELECT n.id AS ne_id, n.broker_id, n.ip, COALESCE(r.via, '') AS via, r.latency_ms, "
            "r.answered_at, r.silent_since, COALESCE(r.said, false) AS said "
            "FROM ne n JOIN broker b ON b.id = n.broker_id LEFT JOIN ne_reach r ON r.ne_id = n.id "
            "WHERE b.enabled AND b.removed_at IS NULL AND COALESCE(r.watched, true) ORDER BY n.id"
        )
        return [dict(r) for r in await cur.fetchall()]

    async def reach_save(self, rows: Iterable[tuple[Any, ...]]) -> None:
        """``(ne_id, via, latency_ms, answered_at, silent_since, said)`` of each, in one write."""
        columns = [list(column) for column in zip(*rows, strict=True)]
        if not columns:
            return
        await self.conn.execute(
            "INSERT INTO ne_reach (ne_id, via, latency_ms, answered_at, silent_since, said) "
            "SELECT n.id, w.via, w.latency_ms, w.answered_at, w.silent_since, w.said "
            "FROM unnest(?::integer[], ?::text[], ?::real[], ?::timestamptz[], ?::timestamptz[], "
            "?::boolean[]) AS w (ne_id, via, latency_ms, answered_at, silent_since, said) "
            "JOIN ne n ON n.id = w.ne_id "
            "ON CONFLICT (ne_id) DO UPDATE SET via = excluded.via, "
            "latency_ms = excluded.latency_ms, answered_at = excluded.answered_at, "
            "silent_since = excluded.silent_since, said = excluded.said",
            tuple(columns),
        )

    async def reach_watch(self, ne_id: int, on: bool) -> None:
        """Whether this element's silence is an alarm. Switched off, what was known is forgotten."""
        await self.conn.execute(
            "INSERT INTO ne_reach (ne_id, watched) VALUES (?, ?) ON CONFLICT (ne_id) DO UPDATE SET "
            "watched = excluded.watched, silent_since = NULL, said = false",
            (ne_id, on),
        )

    async def alarmed_elements(self, oid: str) -> dict[int, tuple[int, str]]:
        """The elements with an active alarm of this class: each one's broker and address."""
        cur = await self.conn.execute(
            "SELECT DISTINCT n.id, n.broker_id, n.ip FROM alarm a "
            "JOIN alarm_class c ON c.id = a.class_id JOIN ne n ON n.id = a.ne_id "
            "WHERE c.oid = ? AND a.status = 'active' ORDER BY n.id",
            (oid,),
        )
        return {int(r[0]): (int(r[1]), str(r[2])) for r in await cur.fetchall()}

    def not_heard(self, ne_id: int, broker_id: int, ip: str, ts: float) -> None:
        """An alarm NetCoreNOC raises itself is about to name this element: it says nothing about
        when the element was last heard, so `ne_id` must not write that it was."""
        self._ne_ids[(broker_id, ip)] = ne_id
        self._touched[("n", ne_id)] = ts

    async def reach_of(self, broker_id: int | None = None) -> dict[int, dict[str, Any]]:
        """Each element's ``state`` — ``answering``, ``silent``, ``never`` (it has not answered
        once, so its silence says nothing) or ``off`` (nobody asks it) — and what was measured."""
        cur = await self.conn.execute(
            "SELECT n.id, r.via, r.latency_ms, r.answered_at, r.silent_since, "
            "COALESCE(r.watched, true) AS watched, m.value AS policy "
            "FROM ne n LEFT JOIN ne_reach r ON r.ne_id = n.id "
            "LEFT JOIN meta m ON m.key = 'config.watch.broker.' || n.broker_id "
            "WHERE (?::integer IS NULL OR n.broker_id = ?) ORDER BY n.id",
            (broker_id, broker_id),
        )
        return {int(r["id"]): _reach(dict(r)) for r in await cur.fetchall()}

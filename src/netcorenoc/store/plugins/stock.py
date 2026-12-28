"""What a customer's inventory plugin brought (ADR #608): circuits into the customer's book, and
when it was last read. Its cables are kept beside the ones read from devices (`network/wiring.py`).

Storage only. A circuit a person wrote or imported is never touched: only one its own source filed.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

from netcorenoc.store.core.base import StoreBase
from netcorenoc.store.noc.circuits import CIRCUIT_COLUMNS


class StockMixin(StoreBase):
    async def circuits_listed(
        self,
        customer_id: int,
        source: str,
        circuits: Sequence[tuple[Mapping[str, Any], str]],
        gone: str,
        now: float,
        actor: str,
    ) -> int:
        """File what a source lists, each with its search text; one it no longer lists stays, with
        the status ``gone``. How many it has here."""
        columns = ", ".join(CIRCUIT_COLUMNS)
        marks = ", ".join("?" for _ in CIRCUIT_COLUMNS)
        same = " OR ".join(f"noc_circuit.{c} <> excluded.{c}" for c in (*CIRCUIT_COLUMNS, "path"))
        # Its own, or what a plugin that is no longer there left behind.
        mine = (
            "(noc_circuit.source = excluded.source OR (noc_circuit.source LIKE 'plugin:%' AND "
            "NOT EXISTS (SELECT 1 FROM plugin p WHERE 'plugin:' || p.id = noc_circuit.source)))"
        )
        await self.conn.executemany(
            f"INSERT INTO noc_circuit (organization_id, {columns}, path, search, source, "  # nosec B608
            f"created_at, created_by, updated_at, updated_by) VALUES (?, {marks}, ?, ?, ?, ?, ?, "
            "?, ?) ON CONFLICT (organization_id, designation) DO UPDATE SET "
            + ", ".join(f"{c} = excluded.{c}" for c in (*CIRCUIT_COLUMNS, "path"))
            + ", search = excluded.search || ' ' || lower(noc_circuit.notes), "
            "version = noc_circuit.version + 1, updated_at = excluded.updated_at, "
            f"updated_by = excluded.updated_by, source = excluded.source WHERE {mine} AND ({same})",
            [
                (
                    customer_id,
                    *(circuit[name] for name in CIRCUIT_COLUMNS),
                    json.dumps(circuit["path"], ensure_ascii=False),
                    search,
                    source,
                    now,
                    actor,
                    now,
                    actor,
                )
                for circuit, search in circuits
            ],
        )
        names = [str(circuit["designation"]) for circuit, _search in circuits]
        await self.conn.execute(
            "UPDATE noc_circuit SET status = ?, version = version + 1, updated_at = ?, "
            "updated_by = ? WHERE organization_id = ? AND source = ? AND status <> ? "
            "AND NOT designation = ANY(?)",
            (gone, now, actor, customer_id, source, gone, names),
        )
        cur = await self.conn.execute(
            "SELECT COUNT(*) FROM noc_circuit WHERE organization_id = ? AND source = ? "
            "AND designation = ANY(?)",
            (customer_id, source, names),
        )
        row = await cur.fetchone()
        return int(row[0]) if row else 0

    async def plugin_stocked(self, plugin_id: int, stock: Mapping[str, Any], now: float) -> None:
        """Its inventory was read whole; as :meth:`plugin_heard`, the error of something else it
        still owes stays."""
        fine = (
            "NOT EXISTS (SELECT 1 FROM plugin_delivery d WHERE d.plugin_id = plugin.id "
            "AND d.status = 'waiting')"
        )
        await self.conn.execute(
            f"UPDATE plugin SET stock = ?, used_at = ?, "  # nosec B608 - a literal
            f"failures = CASE WHEN {fine} THEN 0 ELSE failures END, "
            f"error = CASE WHEN {fine} THEN NULL ELSE error END, "
            f"error_at = CASE WHEN {fine} THEN NULL ELSE error_at END WHERE id = ?",
            (dict(stock), now, plugin_id),
        )

    async def plugin_stock_again(self, plugin_id: int) -> None:
        """Somebody wants it read now."""
        await self.conn.execute(
            "UPDATE plugin SET stock = COALESCE(stock, '{}'::jsonb) || '{\"at\": 0}'::jsonb, "
            "next_at = NULL WHERE id = ?",
            (plugin_id,),
        )

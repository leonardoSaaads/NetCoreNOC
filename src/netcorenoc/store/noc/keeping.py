"""How long a customer's closed cases are kept, and the erasure of those past it (ADR #611).

The rule is the customer's (`customer_keeping`): days after a case closes until its files' bytes
go, and until all that was written in it does. What is erased, and when, is decided in the
database (`erase_cases`, 0072), which the runtime role cannot widen: only closed cases, and one of
several customers only when each of them is past its own rule.
"""

from __future__ import annotations

from typing import Any

from netcorenoc.store.core.base import StoreBase

__all__ = ["NocKeepingMixin"]

DAY_S = 86400.0


class NocKeepingMixin(StoreBase):
    async def customer_keeping(self, customer_id: int) -> dict[str, Any] | None:
        cur = await self.conn.execute(
            "SELECT files_days, cases_days, updated_at, updated_by FROM customer_keeping "
            "WHERE organization_id = ?",
            (customer_id,),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def set_customer_keeping(
        self,
        customer_id: int,
        files_days: int | None,
        cases_days: int | None,
        now: float,
        actor: str,
    ) -> None:
        await self.conn.execute(
            "INSERT INTO customer_keeping (organization_id, files_days, cases_days, updated_at, "
            "updated_by) VALUES (?, ?, ?, ?, ?) ON CONFLICT (organization_id) DO UPDATE SET "
            "files_days = excluded.files_days, cases_days = excluded.cases_days, "
            "updated_at = excluded.updated_at, updated_by = excluded.updated_by",
            (customer_id, files_days, cases_days, now, actor[:160]),
        )

    async def closed_cases(
        self, customer_id: int, files_days: int | None, cases_days: int | None, now: float
    ) -> dict[str, Any]:
        """The customer's closed cases, and how many a rule of so many days would reach today;
        ``shared``: those another customer has a part in, which wait for its rule as well."""
        cur = await self.conn.execute(
            "SELECT count(*) AS closed, min(status_at) AS since, "
            "count(*) FILTER (WHERE cardinality(c.customers) > 1) AS shared, "
            "count(*) FILTER (WHERE c.status_at < ? AND EXISTS (SELECT 1 FROM noc_case_file f "
            "WHERE f.situation_id = c.situation_id AND f.content IS NOT NULL)) AS files, "
            "count(*) FILTER (WHERE c.status_at < ?) AS cases FROM noc_case c "
            "WHERE c.status = 'closed' AND c.erased_at IS NULL AND c.customers @> ARRAY[?::int]",
            (
                None if files_days is None else now - files_days * DAY_S,
                None if cases_days is None else now - cases_days * DAY_S,
                customer_id,
            ),
        )
        row = await cur.fetchone()
        assert row is not None
        return dict(row)

    async def erase_cases(self, what: str, upto: int) -> list[tuple[int, list[int]]]:
        """Erase ``what`` (``files`` or ``cases``) of at most ``upto`` cases past their keeping;
        each one's number and whose it was."""
        cur = await self.conn.execute(
            "SELECT c.situation_id, c.customers FROM erase_cases(?, ?) AS gone (id) "
            "JOIN noc_case c ON c.situation_id = gone.id ORDER BY c.situation_id",
            (what, upto),
        )
        return [(int(r[0]), [int(o) for o in r[1]]) for r in await cur.fetchall()]

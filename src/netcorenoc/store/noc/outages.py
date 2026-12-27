"""A customer's service level and its circuits' outages (ADR #587).

Storage only; `engine/noc/sla.py` measures. **Every statement names the customer**: an outage is
reached through its circuit's customer, and is put on a case only while that customer has an element
in it, so none is ever written or read across two of them. When a case is restored, reopened or
merged, its outages follow by a trigger (0066), not by anybody remembering to.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Any

from netcorenoc.store.core.base import StoreBase
from netcorenoc.store.noc.whose import CUSTOMERS

_OUTAGE = (
    "u.id, u.circuit_id, k.organization_id, k.designation, u.situation_id, u.began_at, u.ended_at, "
    "u.follows, u.counts, u.less_s, u.reason, u.note, u.version, u.updated_at, u.updated_by "
    "FROM noc_outage u JOIN noc_circuit k ON k.id = u.circuit_id"
)
#: What a person says of an outage, in its row's order.
SAID = ("began_at", "ended_at", "follows", "counts", "less_s", "reason", "note")


class OutageMixin(StoreBase):
    # -- the service level ---------------------------------------------------------------------

    async def noc_sla(self, organization_id: int) -> dict[str, Any] | None:
        """What the customer's contract asks; None when it was never turned on."""
        cur = await self.conn.execute(
            "SELECT enabled, goals, zone, begins, since, version, updated_at, updated_by "
            "FROM noc_sla WHERE organization_id = ?",
            (organization_id,),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def noc_put_sla(
        self, organization_id: int, said: Mapping[str, Any], now: float, actor: str
    ) -> None:
        await self.conn.execute(
            "INSERT INTO noc_sla (organization_id, enabled, goals, zone, begins, since, "
            "updated_at, updated_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (organization_id) DO UPDATE SET enabled = EXCLUDED.enabled, "
            "goals = EXCLUDED.goals, zone = EXCLUDED.zone, begins = EXCLUDED.begins, "
            "since = CASE WHEN noc_sla.enabled THEN noc_sla.since ELSE EXCLUDED.since END, "
            "version = noc_sla.version + 1, updated_at = EXCLUDED.updated_at, "
            "updated_by = EXCLUDED.updated_by",
            (organization_id, *(said[n] for n in ("enabled", "goals", "zone", "begins")),
             now, now, actor),
        )  # fmt: skip

    async def noc_sla_customers(self, situation_id: int) -> list[dict[str, Any]]:
        """The case's customers whose service level is kept: the circuits it may put down."""
        cur = await self.conn.execute(
            "SELECT o.id, o.name, l.zone, l.begins FROM noc_case c "  # nosec B608 - a constant
            f"JOIN organization o ON o.id = ANY(COALESCE(c.customers, "
            f"{CUSTOMERS.format(case='c.situation_id')})) "
            "JOIN noc_sla l ON l.organization_id = o.id AND l.enabled "
            "WHERE c.situation_id = ? ORDER BY o.name",
            (situation_id,),
        )
        return [dict(r) for r in await cur.fetchall()]

    # -- outages -------------------------------------------------------------------------------

    async def noc_outages(
        self, organization_id: int, start: float, end: float
    ) -> list[dict[str, Any]]:
        """The customer's outages that touch the time from ``start`` to ``end``, latest first."""
        cur = await self.conn.execute(
            f"SELECT {_OUTAGE} WHERE k.organization_id = ? AND u.began_at < ? "  # nosec B608
            "AND (u.ended_at IS NULL OR u.ended_at >= ?) ORDER BY u.began_at DESC, u.id DESC",
            (organization_id, end, start),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def noc_case_outages(
        self, situation_id: int, organization_ids: Collection[int]
    ) -> list[dict[str, Any]]:
        """The circuits a case put down, of these customers alone."""
        cur = await self.conn.execute(
            f"SELECT {_OUTAGE} WHERE u.situation_id = ? "  # nosec B608 - a constant
            "AND k.organization_id = ANY(?) ORDER BY k.designation, u.id",
            (situation_id, sorted(organization_ids)),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def noc_outage(self, organization_id: int, outage_id: int) -> dict[str, Any] | None:
        cur = await self.conn.execute(
            f"SELECT {_OUTAGE} WHERE u.id = ? AND k.organization_id = ?",  # nosec B608
            (outage_id, organization_id),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def noc_case_clock(
        self, situation_id: int, organization_id: int
    ) -> dict[str, Any] | None:
        """When a case's fault began, by its first alarm (``alarm``) and by its opening (``case``),
        when it was restored, and whether the customer has an element in it (``theirs``). A fault's
        first alarm is its situation's own time: an alarm that comes back is the same row, first
        seen the first time ever."""
        cur = await self.conn.execute(
            'SELECT LEAST(s.created_at, c.opened_at) AS alarm, c.opened_at AS "case", '  # nosec B608
            f"c.restored_at, ? = ANY(COALESCE(c.customers, "
            f"{CUSTOMERS.format(case='c.situation_id')})) AS theirs FROM noc_case c "
            "JOIN situation s ON s.id = c.situation_id WHERE c.situation_id = ?",
            (organization_id, situation_id),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def noc_add_outage(
        self,
        organization_id: int,
        circuit_id: int,
        situation_id: int | None,
        said: Mapping[str, Any],
        now: float,
        actor: str,
    ) -> int | None:
        """One circuit, down; None when it is another customer's, or on the case already."""
        cur = await self.conn.execute(
            f"INSERT INTO noc_outage (circuit_id, situation_id, {', '.join(SAID)}, "  # nosec B608
            "created_at, created_by, updated_at, updated_by) "
            f"SELECT k.id, ?, {', '.join('?' * len(SAID))}, ?, ?, ?, ? FROM noc_circuit k "
            "WHERE k.id = ? AND k.organization_id = ? "
            "ON CONFLICT (circuit_id, situation_id) DO NOTHING RETURNING id",
            (situation_id, *(said[name] for name in SAID), now, actor, now, actor, circuit_id,
             organization_id),
        )  # fmt: skip
        row = await cur.fetchone()
        return int(row[0]) if row else None

    async def noc_change_outage(
        self, outage_id: int, said: Mapping[str, Any], now: float, actor: str
    ) -> None:
        await self.conn.execute(
            f"UPDATE noc_outage SET {', '.join(f'{name} = ?' for name in SAID)}, "  # nosec B608
            "version = version + 1, updated_at = ?, updated_by = ? WHERE id = ?",
            (*(said[name] for name in SAID), now, actor, outage_id),
        )

    async def noc_delete_outage(self, outage_id: int) -> None:
        await self.conn.execute("DELETE FROM noc_outage WHERE id = ?", (outage_id,))

    async def noc_circuit_has_outages(self, circuit_id: int) -> bool:
        cur = await self.conn.execute(
            "SELECT 1 FROM noc_outage WHERE circuit_id = ? LIMIT 1", (circuit_id,)
        )
        return await cur.fetchone() is not None

    # -- the report ----------------------------------------------------------------------------

    async def noc_circuits_measured(self, organization_id: int) -> list[dict[str, Any]]:
        """Every circuit of the customer, with what the report needs of each and ``search``."""
        cur = await self.conn.execute(
            "SELECT id, designation, a_end, z_end, bandwidth, service, rfs_date, cease_date, "
            "search FROM noc_circuit WHERE organization_id = ? ORDER BY designation, id",
            (organization_id,),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def ingest_gaps_between(self, start: float, end: float) -> list[dict[str, Any]]:
        """When this appliance dropped traps from ``start`` to ``end``: what may be missing."""
        cur = await self.conn.execute(
            "SELECT started_at, ended_at FROM ingest_gap WHERE started_at < ? "
            "AND ended_at >= ? ORDER BY started_at",
            (end, start),
        )
        return [dict(r) for r in await cur.fetchall()]

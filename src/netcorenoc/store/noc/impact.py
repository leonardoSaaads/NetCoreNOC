"""What `engine/noc/impact.py` needs to say which circuits a case's faults reach (ADR #609).

Storage only, and every read names its customers: the caller gives the ones its reader may see.
"""

from __future__ import annotations

import json
from collections.abc import Collection
from typing import Any

from netcorenoc.store.core.base import StoreBase

#: The circuits looked at for one case, its own customers' first.
MAX_CIRCUITS = 20_000
#: Critical and major: what takes a circuit down. The rest informs, except what nobody has graded:
#: that is not known to be harmless.
_SERIOUS = 1


class NocImpactMixin(StoreBase):
    async def impact_alarms(self, situation_id: int, always: Collection[str]) -> dict[str, Any]:
        """The case's serious alarms — or, whatever its severity, one of a class in ``always`` —
        that are active; every one it had when none is any more (``over``)."""
        cur = await self.conn.execute(
            "SELECT a.ne_id, c.oid AS class_oid, a.instance, a.varbinds, a.severity_rank, "
            "a.status = 'active' AS active FROM situation_alarm sa "
            "JOIN alarm a ON a.id = sa.alarm_id JOIN alarm_class c ON c.id = a.class_id "
            "WHERE sa.situation_id = ? ORDER BY a.id LIMIT 5000",
            (situation_id,),
        )
        alarms = await self._serious([dict(r) for r in await cur.fetchall()], always)
        active = [a for a in alarms if a["active"]]
        return {"alarms": active or alarms, "over": not active}

    async def _serious(
        self, alarms: list[dict[str, Any]], always: Collection[str]
    ) -> list[dict[str, Any]]:
        catalogue = await self.catalogue()  # type: ignore[attr-defined]
        out = []
        for alarm in alarms:
            rank = catalogue.resolve(str(alarm["class_oid"])).rank_over(alarm["severity_rank"])
            if rank is None or rank <= _SERIOUS or alarm["class_oid"] in always:
                alarm["varbinds"] = json.loads(alarm["varbinds"])
                out.append(alarm)
        return out

    async def active_faults(
        self, organizations: Collection[int] | None, always: Collection[str]
    ) -> list[dict[str, Any]]:
        """The serious alarms active now on these customers' elements (None: every customer's),
        and ``since`` when: its case's start, or its own when that came later."""
        ids = None if organizations is None else sorted(organizations)
        cur = await self.conn.execute(
            "SELECT a.ne_id, c.oid AS class_oid, a.instance, a.varbinds, a.severity_rank, "
            "greatest(a.first_seen, (SELECT max(s.created_at) FROM situation_alarm sa "
            "JOIN situation s ON s.id = sa.situation_id "
            "WHERE sa.alarm_id = a.id AND s.status <> 'resolved')) AS since "
            "FROM alarm a JOIN alarm_class c ON c.id = a.class_id JOIN ne n ON n.id = a.ne_id "
            "JOIN broker b ON b.id = n.broker_id WHERE a.status = 'active' "
            "AND (?::integer[] IS NULL OR COALESCE(n.organization_id, b.organization_id) = ANY(?)) "
            "ORDER BY a.last_seen DESC LIMIT 20000",
            (ids, ids),
        )
        return await self._serious([dict(r) for r in await cur.fetchall()], always)

    async def impact_circuits(
        self,
        organizations: Collection[int] | None,
        first: Collection[int],
        *,
        released_only: bool,
        but: str = "",
    ) -> list[dict[str, Any]]:
        """These customers' circuits (None: every customer's), ``first``'s first. ``released_only``
        as in `noc_circuits`. ``but``: none that is still as that author wrote it — the example a
        new appliance comes with is nobody's circuit."""
        ids = None if organizations is None else sorted(organizations)
        cur = await self.conn.execute(
            "SELECT k.id, k.organization_id AS customer_id, o.name AS customer, k.designation, "
            "k.a_end, k.z_end, k.bandwidth, k.service, k.status, k.owner, k.path "
            "FROM noc_circuit k JOIN organization o ON o.id = k.organization_id "
            "WHERE (?::integer[] IS NULL OR k.organization_id = ANY(?)) "
            "AND (NOT ? OR k.agent_visible) AND k.updated_by <> ? "
            "ORDER BY k.organization_id = ANY(?) DESC, k.id LIMIT ?",
            (ids, ids, released_only, but, sorted(first), MAX_CIRCUITS),
        )
        return [{**dict(r), "path": json.loads(r["path"])} for r in await cur.fetchall()]

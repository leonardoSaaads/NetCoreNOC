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
        catalogue = await self.catalogue()  # type: ignore[attr-defined]
        alarms = []
        for row in await cur.fetchall():
            alarm = dict(row)
            rank = catalogue.resolve(str(alarm["class_oid"])).rank_over(alarm["severity_rank"])
            if rank is None or rank <= _SERIOUS or alarm["class_oid"] in always:
                alarm["varbinds"] = json.loads(alarm["varbinds"])
                alarms.append(alarm)
        active = [a for a in alarms if a["active"]]
        return {"alarms": active or alarms, "over": not active}

    async def impact_circuits(
        self, organizations: Collection[int] | None, first: Collection[int], *, released_only: bool
    ) -> list[dict[str, Any]]:
        """These customers' circuits (None: every customer's), ``first``'s first. ``released_only``
        as in `noc_circuits`."""
        ids = None if organizations is None else sorted(organizations)
        cur = await self.conn.execute(
            "SELECT k.id, k.organization_id AS customer_id, o.name AS customer, k.designation, "
            "k.a_end, k.z_end, k.bandwidth, k.service, k.status, k.owner, k.path "
            "FROM noc_circuit k JOIN organization o ON o.id = k.organization_id "
            "WHERE (?::integer[] IS NULL OR k.organization_id = ANY(?)) "
            "AND (NOT ? OR k.agent_visible) "
            "ORDER BY k.organization_id = ANY(?) DESC, k.id LIMIT ?",
            (ids, ids, released_only, sorted(first), MAX_CIRCUITS),
        )
        return [{**dict(r), "path": json.loads(r["path"])} for r in await cur.fetchall()]

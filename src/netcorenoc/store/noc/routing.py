"""Which agent a case is with, and the tier it has climbed to (ADR #467). Storage only.

The routing and escalation rules are `engine/noc/agent_loop.py` and `engine/noc/agents.py`; these
are the rows they read and write.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from netcorenoc.ingest.vocabulary import known_oids
from netcorenoc.store.core.base import StoreBase
from netcorenoc.store.noc.whose import COVERS, CUSTOMERS, IN_SCOPE, NAMES

#: Statuses in which a case is still the agents' to conclude: not waiting on someone outside the
#: NOC, not confirming a resolution, not over.
_ACTIVE = "('new', 'auto', 'queue', 'working')"
#: The elements ``n`` the alarms of the case ``c`` came from, on their brokers ``b``.
_CASE_ELEMENTS = (
    "JOIN situation_alarm sa ON sa.situation_id = c.situation_id "
    "JOIN alarm a ON a.id = sa.alarm_id JOIN ne n ON n.id = a.ne_id "
    "JOIN broker b ON b.id = n.broker_id "
)
#: Whether the credential ``s`` is for the element ``n``: its address, its customer or none.
_ITS_SECRET = (
    f"{COVERS.format(ip='n.ip', name='host(n.ip)')} AND (s.organization_id IS NULL "
    "OR s.organization_id = COALESCE(n.organization_id, b.organization_id))"
)


class NocRoutingMixin(StoreBase):
    async def noc_case_assign(
        self,
        situation_id: int,
        agent_id: int | None,
        now: float,
        *,
        tier: int | None = None,
        escalated: bool = False,
        with_people: bool = False,
    ) -> None:
        """Route a case to ``agent_id`` (None: to nobody). ``tier`` raises the case's tier;
        ``escalated`` stamps the climb; ``with_people`` marks it past the agents.

        **An agent's ownership moves with the case** (ADR #568): to the agent it is now with, or to
        nobody. A person's never does — they took it, and an agent they ask for helps them."""
        await self.conn.execute(
            "WITH heir AS (SELECT 'token:' || token_id AS ref, name FROM noc_agent "
            "WHERE id = ? AND token_id IS NOT NULL) "
            "UPDATE noc_case SET "
            "owner_ref = CASE WHEN owner_kind = 'agent' THEN (SELECT ref FROM heir) "
            "ELSE owner_ref END, "
            "owner_name = CASE WHEN owner_kind = 'agent' THEN (SELECT name FROM heir) "
            "ELSE owner_name END, "
            "owner_kind = CASE WHEN owner_kind = 'agent' AND NOT EXISTS (SELECT 1 FROM heir) "
            "THEN NULL ELSE owner_kind END, "
            "agent_id = ?, assigned_at = ?, "
            "tier = GREATEST(tier, COALESCE(?, tier)), "
            "escalated_at = CASE WHEN ? THEN ? ELSE escalated_at END, with_people = ?, "
            "version = version + 1, updated_at = ? WHERE situation_id = ?",
            (agent_id, agent_id, now, tier, escalated, now, with_people, now, situation_id),
        )

    async def noc_cases_unrouted(self, limit: int = 100) -> list[int]:
        """Queued cases with no agent and not yet handed to the people."""
        cur = await self.conn.execute(
            "SELECT situation_id FROM noc_case WHERE status = 'queue' AND agent_id IS NULL "
            "AND NOT with_people ORDER BY status_at, situation_id LIMIT ?",
            (limit,),
        )
        return [int(r[0]) for r in await cur.fetchall()]

    async def noc_cases_routed(self, limit: int = 500) -> list[dict[str, Any]]:
        """Cases with an agent that are still the agents' to conclude (`_ACTIVE`)."""
        cur = await self.conn.execute(
            "SELECT c.situation_id, c.agent_id, c.assigned_at, c.priority, c.status, c.tier, "
            f"c.owner_ref, {CUSTOMERS.format(case='c.situation_id')} AS customers "
            "FROM noc_case c "
            f"WHERE c.agent_id IS NOT NULL AND c.status IN {_ACTIVE} "  # nosec B608
            "ORDER BY c.assigned_at, c.situation_id LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def noc_cases_awaiting(self, secret_id: int, statuses: tuple[str, ...]) -> list[int]:
        """Cases in ``statuses`` with an alarm from an element the credential is for (ADR #478)."""
        cur = await self.conn.execute(
            f"SELECT DISTINCT c.situation_id FROM noc_case c {_CASE_ELEMENTS}"  # nosec B608
            f"JOIN noc_secret s ON {_ITS_SECRET} WHERE c.status = ANY(?) AND s.id = ? "
            "ORDER BY c.situation_id",
            (list(statuses), secret_id),
        )
        return [int(r[0]) for r in await cur.fetchall()]

    async def noc_case_access(self, situation_id: int, kinds: Sequence[str]) -> dict[str, str]:
        """How the agents may sign in to each element of a case, by address: `lease`, or `routine`
        where all there is is its network's credential, which a routine alone uses (ADR #608)."""
        cur = await self.conn.execute(
            "SELECT host(n.ip) AS address, bool_or(s.host NOT LIKE '%/%') AS lease "
            f"FROM noc_case c {_CASE_ELEMENTS}JOIN noc_secret s ON {_ITS_SECRET} "  # nosec B608
            "WHERE c.situation_id = ? AND s.agent_access AND s.kind = ANY(?) GROUP BY n.ip",
            (situation_id, sorted(kinds)),
        )
        return {r["address"]: "lease" if r["lease"] else "routine" for r in await cur.fetchall()}

    async def noc_case_devices(self, situation_id: int) -> list[dict[str, Any]]:
        """The elements a case's alarms came from — address, vendor, alarms and how many are
        active, and when the first was raised: what an agent woken about it is told first (ADR
        #478) — the time, since the lab's agent wrote its own guess in a ticket to the carrier.
        An alarm that comes back is the same row, first seen the first time ever: raised, here,
        is never before the situation."""
        cur = await self.conn.execute(
            "SELECT host(n.ip) AS address, n.vendor, COUNT(*) AS alarms, "
            "COUNT(*) FILTER (WHERE a.status = 'active') AS active, "
            "GREATEST(min(a.first_seen), min(s.created_at)) AS since, "
            "array_agg(DISTINCT c.oid) AS oids "
            "FROM situation_alarm sa JOIN alarm a ON a.id = sa.alarm_id "
            "JOIN alarm_class c ON c.id = a.class_id "
            "JOIN situation s ON s.id = sa.situation_id "
            "JOIN ne n ON n.id = a.ne_id WHERE sa.situation_id = ? "
            "GROUP BY n.ip, n.vendor ORDER BY n.ip LIMIT 20",
            (situation_id,),
        )
        out = []
        for row in await cur.fetchall():
            # The element's vendor, or else its traps' enterprise arc's (Huawei, Ciena…).
            named = sorted({v for oid in row["oids"] if (v := known_oids.vendor_of(str(oid)))})
            vendor = row["vendor"] or (named[0] if named else None)
            out.append(
                {**{k: row[k] for k in ("address", "alarms", "active", "since")}, "vendor": vendor}
            )
        return out

    async def noc_agent_loads(self, ne_ids: frozenset[int] | None = None) -> dict[int, int]:
        """Live cases per agent: what routing balances. ``ne_ids``: those of a reader's scope."""
        scope, args = (" AND " + IN_SCOPE, (sorted(ne_ids),)) if ne_ids is not None else ("", ())
        cur = await self.conn.execute(
            "SELECT c.agent_id, COUNT(*) FROM noc_case c WHERE c.agent_id IS NOT NULL "  # nosec B608
            f"AND c.status NOT IN ('resolved', 'closed'){scope} GROUP BY c.agent_id",
            args,
        )
        return {int(r[0]): int(r[1]) for r in await cur.fetchall()}

    async def noc_agent_cases(
        self, agent_id: int, limit: int = 50, ne_ids: frozenset[int] | None = None
    ) -> list[dict[str, Any]]:
        """The cases an agent has, or took, most recent first — for its page. A reader limited to
        ``ne_ids`` is told a root only when it is one of theirs."""
        cur = await self.conn.execute(
            "SELECT c.situation_id, c.status, c.priority, c.title, c.tier, c.updated_at, "
            f"{NAMES} "  # nosec B608 - literals
            "FROM noc_case c JOIN situation s ON s.id = c.situation_id "
            "WHERE c.agent_id = ? OR c.situation_id IN (SELECT DISTINCT situation_id "
            "FROM noc_agent_run WHERE agent_id = ? AND situation_id IS NOT NULL) "
            "ORDER BY c.updated_at DESC LIMIT ?",
            (agent_id, agent_id, limit),
        )
        rows = [dict(r) for r in await cur.fetchall()]
        named = await self.called_by_root(rows, ne_ids)  # type: ignore[attr-defined]
        kept = ("situation_id", "status", "priority", "title", "tier", "updated_at")
        name = "situation_name" if ne_ids is None else "root_name"
        return [{k: row[k] for k in kept} | {"situation_name": row[name]} for row in named]

    async def noc_case_neighbours(self, situation_id: int, since: float) -> list[dict[str, Any]]:
        """Other cases on the same devices as this one — live, or changed since ``since`` — newest
        first: what an agent needs to send a customer to the case their alarm belongs to (ADR
        #521; the lab's agent called a second span's outage on the same node a "transient")."""
        cur = await self.conn.execute(
            "SELECT c.situation_id, c.title, c.status FROM noc_case c "
            "WHERE c.situation_id <> ? AND c.situation_id IN ("
            "SELECT sa.situation_id FROM situation_alarm sa JOIN alarm a ON a.id = sa.alarm_id "
            "WHERE a.ne_id IN (SELECT a2.ne_id FROM situation_alarm sa2 "
            "JOIN alarm a2 ON a2.id = sa2.alarm_id WHERE sa2.situation_id = ?)) "
            "AND (c.status NOT IN ('resolved', 'closed') OR c.updated_at >= to_timestamp(?)) "
            "ORDER BY c.situation_id DESC LIMIT 5",
            (situation_id, situation_id, since),
        )
        return [dict(r) for r in await cur.fetchall()]

"""Two appliances on one schema: the records a standby hands over, and who is who (ADR #542).

Every method here runs on the writer, and the caller holds `store.lock` and commits, as for every
other write (`StoreBase.lock`). A standby has no engine and holds no instance lock, but it has a
writer connection: it writes nothing but its own rows here and its own spool cursor in ``meta``.
`may_try` writes nothing: it is when the standby's wait (`lifecycle._take_instance`) tries.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from typing import Any

from netcorenoc.store.core.base import StoreBase

__all__ = ["StandbyMixin", "may_try"]


async def may_try(grace: float, hook: object) -> bool:
    """Whether to try for the instance lock now: past the grace after this store's reconnect
    (`lifecycle.STANDBY_GRACE_S`), or the hook knows the leader is gone (ADR #555). On Kubernetes
    the hook's ``leader_gone`` asks whether any other appliance pod is Ready: one whose node
    stopped reporting is not, and its database session went with it, so the grace would leave the
    lock to nobody (30 s of lost traps in the two-node drill). A hook without it never knows, and
    the grace stays; outside the grace the hook is not asked."""
    if time.monotonic() >= grace:
        return True
    gone = getattr(hook, "leader_gone", None)
    return gone is not None and bool(await gone())


class StandbyMixin(StoreBase):
    async def hand_over(self, spool: str, records: Sequence[tuple[int, bytes]], by: str) -> int:
        """Queue ``records`` (``(seq, payload)`` of spool ``spool``) for the leader; how many were
        new. A record handed over before — the standby stopped between this and its commit — is
        passed over, not queued twice. The caller moves its cursor in the same transaction."""
        if not records:
            return 0
        cur = await self.conn.execute(
            "INSERT INTO spool_handoff (spool, seq, payload, handed_by) "
            "SELECT ?, s, p, ? FROM unnest(CAST(? AS bigint[]), CAST(? AS bytea[])) AS r(s, p) "
            "ON CONFLICT (spool, seq) DO NOTHING",
            (spool, by, [seq for seq, _ in records], [payload for _, payload in records]),
        )
        return cur.rowcount

    async def handed_over(self, limit: int) -> list[tuple[str, int, bytes]]:
        """The oldest records waiting for the leader: ``(spool, seq, payload)``, in each spool's
        order, the spool handed over first coming first."""
        cur = await self.conn.execute(
            "SELECT spool, seq, payload FROM spool_handoff ORDER BY handed_at, spool, seq LIMIT ?",
            (limit,),
        )
        return [(str(r[0]), int(r[1]), bytes(r[2])) for r in await cur.fetchall()]

    async def forget_handed(self, spool: str, last: int) -> None:
        """Every record of ``spool`` up to ``last``: the leader's spool holds them now."""
        await self.conn.execute(
            "DELETE FROM spool_handoff WHERE spool = ? AND seq <= ?", (spool, last)
        )

    async def report_instance(self, name: str, role: str, since: float, version: str) -> None:
        """This process, as it is now: its role, since when, and that it was seen just now."""
        await self.conn.execute(
            "INSERT INTO appliance_instance (name, role, since, seen_at, version) "
            "VALUES (?, ?, to_timestamp(?), now(), ?) "
            "ON CONFLICT (name) DO UPDATE SET role = excluded.role, since = excluded.since, "
            "seen_at = excluded.seen_at, version = excluded.version",
            (name, role, since, version),
        )

    async def forget_instances(self, older_than_s: float, leader: str) -> None:
        """Processes not seen for this long — gone, renamed, or replaced by a new pod — and every
        other row that says *leader*: only ``leader`` holds the instance lock. A former leader that
        comes back as a standby reports itself again."""
        await self.conn.execute(
            "DELETE FROM appliance_instance WHERE seen_at < now() - make_interval(secs => ?) "
            "OR (role = 'leader' AND name <> ?)",
            (older_than_s, leader),
        )

    async def end_interrupted(self, now: float) -> tuple[list[dict[str, Any]], int]:
        """Takeover hygiene (ADR #542): end what the previous leader left running — the agent runs
        it ended (``id``, ``agent_id``, ``situation_id``, for the caller to resume, ADR #543) and
        how many model searches.

        Called once, by the process that has just taken the instance lock, before its loops start:
        nothing of its own runs yet, and no other process can (the lock). An agent run of an
        in-process adapter (``claude``, ``openai``) died with the process that drove it; left
        `running`, its agent never started another and its case waited out the run's time limit.
        A ``webhook`` or ``external`` agent drives its own run from outside and is left alone. A
        search's process was this appliance's child. The playbook runs have their own sweep
        (`noc_runs_abandoned`), which sends their cases back to the queue."""
        cur = await self.conn.execute(
            "WITH ended AS (UPDATE noc_agent_run r SET status = 'failed', ended_at = ?, "
            "error = 'interrupted: the appliance that ran it stopped' FROM noc_agent a "
            "WHERE a.id = r.agent_id AND r.status = 'running' "
            "AND a.adapter IN ('claude', 'openai') "
            "RETURNING r.id, r.agent_id, r.situation_id), idle AS (UPDATE noc_agent "
            "SET status = 'idle' WHERE status = 'running' AND id IN (SELECT agent_id FROM ended) "
            "RETURNING id) SELECT id, agent_id, situation_id FROM ended ORDER BY id",
            (now,),
        )
        ended = [dict(r) for r in await cur.fetchall()]
        searches = await self.conn.execute(
            "UPDATE search_run SET status = 'failed', finished_at = ?, "
            "note = 'interrupted: the appliance that ran it stopped' WHERE status = 'running'",
            (now,),
        )
        return ended, searches.rowcount

    async def instances(self) -> list[dict[str, Any]]:
        """Every process on this schema: name, role, since, seconds since it was seen, version."""
        cur = await self.conn.execute(
            "SELECT name, role, extract(epoch FROM since) AS since, "
            "extract(epoch FROM now() - seen_at) AS age, version "
            "FROM appliance_instance ORDER BY role, name"
        )
        rows = await cur.fetchall()
        return [
            {
                "name": str(r["name"]),
                "role": str(r["role"]),
                "since": float(r["since"]),
                "seen_s": round(float(r["age"]), 1),
                "version": str(r["version"]),
            }
            for r in rows
        ]

    async def handoff_waiting(self) -> int:
        """Records handed over and not yet in the leader's spool."""
        cur = await self.conn.execute("SELECT count(*) FROM spool_handoff")
        row = await cur.fetchone()
        return int(row[0]) if row else 0

"""Playbooks, their runs, and what the executor needs from the vault and the broker (ADRs #462,
#463).

Storage only. What a playbook may say is `engine/noc/playbook.py`; how one runs is
`engine/noc/runbook.py`. The one read here that returns a sealed credential is
:meth:`NocPlaybookMixin.noc_secret_for`, for the executor's caller to open in process.
"""

from __future__ import annotations

import contextlib
import ipaddress
from collections.abc import Mapping, Sequence
from typing import Any

from netcorenoc.ingest.vocabulary import ports
from netcorenoc.store.core import rows
from netcorenoc.store.core.base import StoreBase
from netcorenoc.store.noc.whose import COVERS

_PLAYBOOK = (
    "id, name, document, version, enabled, source_case, created_at, created_by, updated_at, "
    "updated_by, organization_id, tier, "
    # ADR #492: the customer a routine is for, by name; NULL for every customer.
    "(SELECT o.name FROM organization o WHERE o.id = organization_id) AS customer"
)


#: The most alarms of a situation a routine looks among for where it works.
PLACES = 200


def _ip(host: str) -> str | None:
    """The address, when that is what it is and not a name."""
    with contextlib.suppress(ValueError):
        return str(ipaddress.ip_address(host))
    return None


def _places(alarms: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Where each alarm is: its element's address and vendor, its part and its port — which is
    another alarm's of the same element when its own trap names none (ADR #598)."""
    element = {
        a["ne_id"]: ports.of([b for b in alarms if b["ne_id"] == a["ne_id"]]) for a in alarms
    }
    found = []
    for alarm in alarms:
        own = ports.of([alarm])
        where = own if own["interface"] else element[alarm["ne_id"]]
        # An element with no part learned yet is its own entity: its port says more.
        part = alarm["entity"] or where["interface"]
        found.append({"ip": alarm["ip"], "vendor": alarm["vendor"], "entity": part, **where})
    return found


class NocPlaybookMixin(StoreBase):
    async def noc_playbooks(self, *, enabled_only: bool = False) -> list[dict[str, Any]]:
        where = "WHERE enabled " if enabled_only else ""
        cur = await self.conn.execute(
            f"SELECT {_PLAYBOOK}, (SELECT COUNT(*) FROM noc_playbook_run r "  # nosec B608
            "WHERE r.playbook_id = p.id) AS runs, (SELECT MAX(started_at) FROM noc_playbook_run r "
            f"WHERE r.playbook_id = p.id) AS last_run_at FROM noc_playbook p {where}"
            # ADR #492: a customer's own routines before every customer's, then oldest first.
            "ORDER BY organization_id IS NULL, organization_id, id"
        )
        return [dict(r) for r in await cur.fetchall()]

    async def noc_playbook(self, playbook_id: int) -> dict[str, Any] | None:
        cur = await self.conn.execute(
            f"SELECT {_PLAYBOOK} FROM noc_playbook WHERE id = ?",  # nosec B608 - a literal
            (playbook_id,),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def noc_create_playbook(
        self,
        name: str,
        document: str,
        source_case: int | None,
        now: float,
        actor: str,
        *,
        organization_id: int | None = None,
        tier: int = 1,
    ) -> int:
        cur = await self.conn.execute(
            "INSERT INTO noc_playbook (name, document, source_case, created_at, created_by, "
            "updated_at, updated_by, organization_id, tier) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "RETURNING id",
            (name, document, source_case, now, actor, now, actor, organization_id, tier),
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def noc_update_playbook(
        self,
        playbook_id: int,
        name: str,
        document: str,
        now: float,
        actor: str,
        *,
        organization_id: int | None = None,
        tier: int = 1,
    ) -> None:
        await self.conn.execute(
            "UPDATE noc_playbook SET name = ?, document = ?, version = version + 1, "
            "updated_at = ?, updated_by = ?, organization_id = ?, tier = ? WHERE id = ?",
            (name, document, now, actor, organization_id, tier, playbook_id),
        )

    async def noc_enable_playbook(
        self, playbook_id: int, enabled: bool, now: float, actor: str
    ) -> None:
        await self.conn.execute(
            "UPDATE noc_playbook SET enabled = ?, updated_at = ?, updated_by = ? WHERE id = ?",
            (enabled, now, actor, playbook_id),
        )

    # ADR #501: each version of a routine, kept whole, with who wrote it and why.

    async def noc_playbook_keep_version(
        self, playbook_id: int, now: float, actor: str, note: str = ""
    ) -> None:
        """Keep the routine as it now stands as its version — in the transaction that wrote it."""
        await self.conn.execute(
            "INSERT INTO noc_playbook_version (playbook_id, version, name, document, "
            "organization_id, tier, written_at, written_by, note) SELECT id, version, name, "
            "document, organization_id, tier, ?, ?, ? FROM noc_playbook WHERE id = ?",
            (now, actor, note, playbook_id),
        )

    async def noc_playbook_versions(
        self, playbook_id: int, limit: int = 30
    ) -> list[dict[str, Any]]:
        """A routine's versions, newest first, each with how its runs ended (``outcomes``)."""
        cur = await self.conn.execute(
            "SELECT version, name, organization_id, tier, written_at, written_by, note "
            "FROM noc_playbook_version WHERE playbook_id = ? ORDER BY version DESC LIMIT ?",
            (playbook_id, limit),
        )
        versions = [dict(r) for r in await cur.fetchall()]
        cur = await self.conn.execute(
            "SELECT version, COALESCE(outcome, 'running') AS outcome, COUNT(*) AS n "
            "FROM noc_playbook_run WHERE playbook_id = ? GROUP BY version, outcome",
            (playbook_id,),
        )
        tally: dict[int, dict[str, int]] = {}
        for row in await cur.fetchall():
            tally.setdefault(int(row["version"]), {})[str(row["outcome"])] = int(row["n"])
        for v in versions:
            v["outcomes"] = tally.get(int(v["version"]), {})
        return versions

    async def noc_playbook_version(self, playbook_id: int, version: int) -> dict[str, Any] | None:
        cur = await self.conn.execute(
            "SELECT playbook_id, version, name, document, organization_id, tier, written_at, "
            "written_by, note FROM noc_playbook_version WHERE playbook_id = ? AND version = ?",
            (playbook_id, version),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    # ADR #539: a routine's draft, kept while its author checks it — its author's alone.

    async def noc_draft(
        self, draft_id: int, owner_ref: str, fresh_after: float
    ) -> dict[str, Any] | None:
        """The author's draft, if it is theirs and was touched after `fresh_after`."""
        cur = await self.conn.execute(
            "SELECT id, playbook_id, base_version, document, updated_at FROM noc_playbook_draft "
            "WHERE id = ? AND owner_ref = ? AND updated_at > ?",
            (draft_id, owner_ref, fresh_after),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def noc_draft_save(
        self,
        draft_id: int | None,
        owner_ref: str,
        document: str,
        now: float,
        *,
        playbook_id: int | None = None,
        base_version: int | None = None,
        keep: int,
        fresh_after: float,
    ) -> int | None:
        """Write a new draft (`draft_id` None) or replace the author's own; its id, or None when
        there is no such draft of theirs. Then the stale drafts go — every author's untouched since
        `fresh_after`, and this author's beyond the newest `keep`."""
        if draft_id is None:
            cur = await self.conn.execute(
                "INSERT INTO noc_playbook_draft (owner_ref, playbook_id, base_version, document, "
                "updated_at) VALUES (?, ?, ?, ?, ?) RETURNING id",
                (owner_ref, playbook_id, base_version, document, now),
            )
        else:
            cur = await self.conn.execute(
                "UPDATE noc_playbook_draft SET document = ?, updated_at = ? "
                "WHERE id = ? AND owner_ref = ? AND updated_at > ? RETURNING id",
                (document, now, draft_id, owner_ref, fresh_after),
            )
        row = await cur.fetchone()
        await self.conn.execute(
            "DELETE FROM noc_playbook_draft WHERE updated_at <= ? OR (owner_ref = ? AND id NOT IN "
            "(SELECT id FROM noc_playbook_draft WHERE owner_ref = ? "
            "ORDER BY updated_at DESC, id DESC LIMIT ?))",
            (fresh_after, owner_ref, owner_ref, keep),
        )
        return int(row[0]) if row else None

    async def noc_draft_drop(self, draft_id: int, owner_ref: str) -> None:
        """The draft is stored as a routine: it is done with."""
        await self.conn.execute(
            "DELETE FROM noc_playbook_draft WHERE id = ? AND owner_ref = ?", (draft_id, owner_ref)
        )

    async def noc_runs(
        self, *, playbook_id: int | None = None, situation_id: int | None = None, limit: int = 20
    ) -> list[dict[str, Any]]:
        cur = await self.conn.execute(
            "SELECT r.id, r.playbook_id, p.name, r.version, r.situation_id, r.started_at, "
            "r.ended_at, r.outcome, r.trace, r.started_by FROM noc_playbook_run r "
            "JOIN noc_playbook p ON p.id = r.playbook_id "
            "WHERE (?::bigint IS NULL OR r.playbook_id = ?) "
            "AND (?::bigint IS NULL OR r.situation_id = ?) ORDER BY r.id DESC LIMIT ?",
            (playbook_id, playbook_id, situation_id, situation_id, limit),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def noc_run_start(
        self,
        playbook_id: int,
        version: int,
        sid: int | None,
        now: float,
        started_by: str | None = None,
    ) -> int:
        cur = await self.conn.execute(
            "INSERT INTO noc_playbook_run (playbook_id, version, situation_id, started_at, "
            "started_by) VALUES (?, ?, ?, ?, ?) RETURNING id",
            (playbook_id, version, sid, now, started_by),
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def noc_runs_open(self, sid: int) -> list[dict[str, Any]]:
        """The routines on a case right now: what it is, who asked, since when (ADR #596)."""
        cur = await self.conn.execute(
            "SELECT r.id, p.name, r.started_by, r.started_at FROM noc_playbook_run r "
            "JOIN noc_playbook p ON p.id = r.playbook_id "
            "WHERE r.situation_id = ? AND r.ended_at IS NULL ORDER BY r.id",
            (sid,),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def noc_run_end(self, run_id: int, now: float, outcome: str, trace: str) -> None:
        with rows.appliance():  # its case may have been merged into another meanwhile
            await self.conn.execute(
                "UPDATE noc_playbook_run SET ended_at = ?, outcome = ?, trace = ? WHERE id = ?",
                (now, outcome, trace, run_id),
            )

    async def noc_runs_abandoned(self, now: float) -> dict[int, bool]:
        """Close every run a restart interrupted; returns their live cases, each with whether it
        is still in `auto` — else somebody asked for the run and waits for it (ADR #596)."""
        cur = await self.conn.execute(
            "UPDATE noc_playbook_run SET ended_at = ?, outcome = 'error' WHERE ended_at IS NULL "
            "RETURNING situation_id",
            (now,),
        )
        # A run asked for with no case (ADR #533) has none to send back to the queue.
        sids = sorted({int(r[0]) for r in await cur.fetchall() if r[0] is not None})
        if not sids:
            return {}
        cur = await self.conn.execute(
            "SELECT situation_id, status = 'auto' FROM noc_case WHERE situation_id = ANY(?) "
            "AND status NOT IN ('resolved', 'closed') ORDER BY situation_id",
            (sids,),
        )
        return {int(r[0]): bool(r[1]) for r in await cur.fetchall()}

    async def noc_situation_facts(self, situation_id: int) -> dict[str, Any]:
        """What a playbook matches on and fills in: the members' vendors and trap OIDs, the
        severity the Broker shows — the worst of its alarms', as its case's priority (ADR #598:
        the situation's own is empty until a person or autonomy sets it) — and the root alarm's
        element address, vendor, entity key and port. ``places`` is the same of each alarm, the
        root's first (ADR #600), only on elements of the root's own customer: a routine never
        reaches another's."""
        cur = await self.conn.execute(
            "SELECT DISTINCT n.vendor, c.oid FROM situation_alarm sa "
            "JOIN alarm a ON a.id = sa.alarm_id JOIN ne n ON n.id = a.ne_id "
            "JOIN alarm_class c ON c.id = a.class_id WHERE sa.situation_id = ? "
            "ORDER BY n.vendor, c.oid",
            (situation_id,),
        )
        rows = [dict(r) for r in await cur.fetchall()]
        cur = await self.conn.execute(
            "SELECT a.id AS alarm_id, a.ne_id, "
            # ADR #492: the customer the root element is in, which a routine for one matches on.
            "COALESCE(n.organization_id, (SELECT id FROM organization WHERE is_default "
            "ORDER BY id LIMIT 1)) AS organization_id FROM situation s "
            "LEFT JOIN alarm a ON a.id = COALESCE(s.root_alarm_id, (SELECT MIN(alarm_id) "
            "FROM situation_alarm WHERE situation_id = s.id)) LEFT JOIN ne n ON n.id = a.ne_id "
            "WHERE s.id = ?",
            (situation_id,),
        )
        head = dict(await cur.fetchone() or {})
        cur = await self.conn.execute(
            "SELECT a.ne_id, host(n.ip) AS ip, n.vendor, NULLIF(e.key, host(n.ip)) AS entity, "
            "a.instance, a.varbinds FROM situation_alarm sa JOIN alarm a ON a.id = sa.alarm_id "
            "JOIN ne n ON n.id = a.ne_id LEFT JOIN entity e ON e.id = a.entity_id "
            "WHERE sa.situation_id = ? AND COALESCE(n.organization_id, (SELECT id FROM "
            "organization WHERE is_default ORDER BY id LIMIT 1)) = ? "
            "ORDER BY a.id <> ?, a.ne_id <> ?, a.first_seen, a.id LIMIT ?",
            (
                situation_id,
                head.get("organization_id"),
                head.get("alarm_id"),
                head.get("ne_id"),
                PLACES,
            ),
        )
        places = _places([dict(r) for r in await cur.fetchall()])
        nowhere = dict.fromkeys(("ip", "vendor", "entity", "interface", "port", "index"))
        return {
            "vendors": sorted({str(r["vendor"]) for r in rows if r["vendor"]}),
            "trap_oids": sorted({str(r["oid"]) for r in rows}),
            "severity": await self.noc_case_severity(situation_id),  # type: ignore[attr-defined]
            **(places[0] if places else nowhere),
            "places": places,
            "organization_id": head.get("organization_id"),
        }

    async def noc_secret_for(
        self,
        host: str,
        kinds: Sequence[str],
        least: str = "view_only",
        customers: Sequence[int] | None = None,
    ) -> dict[str, Any] | None:
        """The credential agents may use for ``host``, of one of ``kinds``, granting at least
        ``least`` — sealed, for the executor's caller to open in process. The **least** access
        level that suffices comes first: a read-only command is never sent with root. With
        ``customers`` (ADR #533), only one of those customers' credentials, or one of no
        customer's: a routine on one customer's case never logs in with another's. The device's
        own comes before its network's (ADR #608), and the smaller network before the larger."""
        rank = (
            "CASE access_level WHEN 'view_only' THEN 0 WHEN 'diagnostic' THEN 1 "
            "WHEN 'operator' THEN 2 ELSE 3 END"
        )
        floor = {"view_only": 0, "diagnostic": 1, "operator": 2, "root": 3}[least]
        cur = await self.conn.execute(
            "SELECT id, ref, name, kind, access_level, host, port, protocol_version, version, "
            f"sealed, host_key FROM noc_secret s WHERE {COVERS.format(ip='?::inet', name='?')} "
            "AND agent_access AND kind = ANY(?) "
            "AND (?::boolean OR organization_id IS NULL OR organization_id = ANY(?)) "
            f"AND {rank} >= ? ORDER BY CASE WHEN host LIKE '%/%' "  # nosec B608 - literals
            f"THEN masklen(host::cidr) ELSE 129 END DESC, {rank}, id LIMIT 1",
            (_ip(host), host, sorted(kinds), customers is None, list(customers or []), floor),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def noc_set_host_key(self, secret_id: int, key: str | None, now: float) -> None:
        """Pin (or, with ``None``, forget) the SSH host key a credential's device presented."""
        await self.conn.execute(
            "UPDATE noc_secret SET host_key = ?, host_key_at = ? WHERE id = ?",
            (key, now if key else None, secret_id),
        )

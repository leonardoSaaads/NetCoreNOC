"""The append-only, hash-chained audit log.

``prune_audit`` is the one sanctioned deleter (DECISIONS v0.2 #3): the schema's
`prune_audit_log` function (0032, ADR #453), which runs as the schema's owner, sets the
transaction-local `netcorenoc.prune` the `forbid_change()` trigger honours, deletes only rows older
than its cutoff — never less than a day old — and clears it again, so the surviving suffix stays
verifiable and no other statement can delete a row.

Each row carries ``mac`` since ADR #453, an HMAC of its ``entry_hash`` under the appliance's secret
key, and every append takes a transaction-scoped advisory lock first: the CLI is another process
appending to the same chain, which `store.lock` does not reach.
"""

from __future__ import annotations

import json
from typing import Any

from netcorenoc.store.core import rows as whose
from netcorenoc.store.core.base import StoreBase
from netcorenoc.store.noc.whose import CUSTOMERS

#: The advisory lock every audit append takes: "ncaudit" as a 64-bit key.
AUDIT_LOCK_KEY = int.from_bytes(b"ncaudit", "big")

_ROW = "SELECT ARRAY[organization_id] FROM {} WHERE id = ?::bigint"
_CASES = (
    "SELECT COALESCE(c.customers, "  # nosec B608 - fixed text
    f"{CUSTOMERS.format(case='s.id')}) FROM situation s "
    "LEFT JOIN noc_case c ON c.situation_id = s.id WHERE s.id = ?::bigint"
)
_ELEMENT = (
    "SELECT ARRAY[COALESCE(n.organization_id, b.organization_id)] FROM ne n "
    "JOIN broker b ON b.id = n.broker_id WHERE n.id = "
)
#: Whose an object is, by the kind an audit row names it with (ADR #611). A kind that is not here
#: is the appliance's own: a person, a setting, a model.
_WHOSE: dict[str, str] = {
    "organization": "SELECT ARRAY[id] FROM organization WHERE id = ?::bigint",
    "broker": _ROW.format("broker"),
    "broker_proxy": _ROW.format("broker"),
    "ne": f"{_ELEMENT}?::bigint",
    "alarm": f"{_ELEMENT}(SELECT ne_id FROM alarm WHERE id = ?::bigint)",  # nosec B608 - fixed
    "situation": _CASES,
    "noc_case": _CASES,
    "noc_secret": _ROW.format("noc_secret"),
    "noc_playbook": _ROW.format("noc_playbook"),
    "plugin": _ROW.format("plugin"),
    "maintenance_window": _ROW.format("maintenance_window"),
}
_COLUMNS = (
    "id, ts, actor, role, source_ip, action, object_type, object_id, outcome, details, customers"
)


class AuditLogMixin(StoreBase):
    async def audit_serialize(self) -> None:
        """Hold the chain's tail until this transaction ends, across processes."""
        with whose.appliance():  # the chain is one, whoever is asking (ADR #610)
            await self.conn.execute("SELECT pg_advisory_xact_lock(?)", (AUDIT_LOCK_KEY,))

    async def audit_whose(self, object_type: str | None, object_id: str | None) -> list[int]:
        """The customers an audit row naming that object is about; none for the appliance's own."""
        sql = _WHOSE.get(object_type or "")
        if sql is None or not (object_id or "").isdecimal() or len(object_id or "") > 18:
            return []
        with whose.appliance():
            cur = await self.conn.execute(sql, (int(object_id or 0),))
            row = await cur.fetchone()
        return sorted({int(c) for c in row[0] if c is not None}) if row else []

    async def audit_last_hash(self) -> str:
        """entry_hash of the newest audit row, or the genesis hash for an empty chain."""
        with whose.appliance():
            cur = await self.conn.execute(
                "SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1"
            )
            row = await cur.fetchone()
        return str(row[0]) if row else "0" * 64

    async def audit_next_id(self) -> int:
        """The id the next appended row will take (reserved under the store lock)."""
        with whose.appliance():
            cur = await self.conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM audit_log")
            row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def audit_insert(
        self, entry: dict[str, Any], prev_hash: str, entry_hash: str, mac: str | None = None
    ) -> None:
        details = json.dumps(entry["details"], sort_keys=True, separators=(",", ":"))
        with whose.appliance():
            await self.conn.execute(
                f"INSERT INTO audit_log ({_COLUMNS}, prev_hash, entry_hash, mac) "  # nosec B608
                "VALUES (:id, :ts, :actor, :role, :source_ip, :action, :object_type, :object_id, "
                ":outcome, :details, :customers, :prev_hash, :entry_hash, :mac)",
                {
                    **entry,
                    "details": details,
                    "customers": entry.get("customers"),
                    "prev_hash": prev_hash,
                    "entry_hash": entry_hash,
                    "mac": mac,
                },
            )

    async def audit_all(self) -> list[dict[str, Any]]:
        """Every audit row in id (chain) order — for verify and export."""
        cur = await self.conn.execute(
            f"SELECT {_COLUMNS}, prev_hash, entry_hash, mac "  # nosec B608 - fixed text
            "FROM audit_log ORDER BY id"
        )
        return [dict(r) for r in await cur.fetchall()]

    async def audit_tail(self) -> tuple[int, str]:
        """``(id, entry_hash)`` of the newest row; ``(0, genesis)`` for an empty chain."""
        cur = await self.conn.execute(
            "SELECT id, entry_hash FROM audit_log ORDER BY id DESC LIMIT 1"
        )
        row = await cur.fetchone()
        return (int(row[0]), str(row[1])) if row else (0, "0" * 64)

    async def audit_page(
        self, after: int, upto: int, limit: int, customer: int | None = None
    ) -> list[dict[str, Any]]:
        """Rows ``after < id <= upto`` in chain order, at most ``limit``: the export, a page at a
        time from a reader, instead of the whole log in memory under the write lock (ADR #453).
        ``customer``: the rows about that one alone (ADR #611)."""
        cur = await self.conn.execute(
            f"SELECT {_COLUMNS}, prev_hash, entry_hash FROM audit_log "  # nosec B608 - fixed text
            "WHERE id > ? AND id <= ? AND (?::int IS NULL OR customers @> ARRAY[?::int]) "
            "ORDER BY id LIMIT ?",
            (after, upto, customer, customer, limit),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def list_audit(
        self,
        limit: int,
        *,
        since: float | None = None,
        until: float | None = None,
        actor: str | None = None,
        words: tuple[str, ...] | None = None,
        outcome: str | None = None,
        text: str | None = None,
        before_id: int | None = None,
        customer: int | None = None,
    ) -> list[dict[str, Any]]:
        """Most-recent audit rows for the viewer, newest first (no hashes; details as JSON text).

        ADR #486: narrowed by a period (``since``/``until``, epoch seconds), a person (``actor``,
        exact), a section (``words``: the first words of its actions), an ``outcome``, and
        ``text`` — a case-insensitive substring of the action, the actor or the object; paged with
        ``before_id``; ``customer``, the rows about that one (ADR #611). Every value is a bound
        parameter; ``text`` has its LIKE wildcards escaped.
        """
        where: list[str] = []
        params: list[Any] = []
        if since is not None:
            where.append("ts >= ?")
            params.append(since)
        if until is not None:
            where.append("ts <= ?")
            params.append(until)
        if actor:
            where.append("actor = ?")
            params.append(actor)
        if words:
            where.append("split_part(action, '.', 1) = ANY(?)")
            params.append(list(words))
        if outcome:
            where.append("outcome = ?")
            params.append(outcome)
        if text:
            escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            needle = f"%{escaped}%"
            where.append(
                "(action ILIKE ? OR actor ILIKE ? OR coalesce(object_type, '') || '/' || "
                "coalesce(object_id, '') ILIKE ?)"
            )
            params += [needle, needle, needle]
        if before_id is not None:
            where.append("id < ?")
            params.append(before_id)
        if customer is not None:
            where.append("customers @> ARRAY[?::int]")
            params.append(customer)
        clause = f"WHERE {' AND '.join(where)} " if where else ""
        cur = await self.conn.execute(
            f"SELECT {_COLUMNS} FROM audit_log {clause}ORDER BY id DESC LIMIT ?",  # nosec B608 - fixed text
            (*params, limit),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def audit_facets(self) -> dict[str, Any]:
        """What the audit log's filters can offer: who appears in it and how often, each action's
        count, and the first and last timestamps (ADR #486). Aggregates only."""
        cur = await self.conn.execute(
            "SELECT actor, COUNT(*) AS n FROM audit_log GROUP BY actor ORDER BY n DESC LIMIT 200"
        )
        actors = [{"actor": r[0], "count": int(r[1])} for r in await cur.fetchall()]
        cur = await self.conn.execute(
            "SELECT action, COUNT(*) AS n FROM audit_log GROUP BY action ORDER BY action"
        )
        actions = {str(r[0]): int(r[1]) for r in await cur.fetchall()}
        cur = await self.conn.execute("SELECT MIN(ts), MAX(ts), COUNT(*) FROM audit_log")
        row = await cur.fetchone()
        assert row is not None
        return {
            "actors": actors,
            "actions": actions,
            "first": row[0],
            "last": row[1],
            "total": int(row[2]),
        }

    async def prune_audit(self, cutoff: float) -> int:
        """Delete audit rows older than cutoff. The one sanctioned deleter (DECISIONS v0.2 #3),
        and since ADR #453 a function, `prune_audit_log`, that runs as the schema's owner: the
        runtime role may hold no DELETE on `audit_log` at all, and the function refuses a cutoff
        less than a day old. Pruning only the oldest rows keeps the surviving suffix verifiable;
        it runs in the caller's locked transaction."""
        cur = await self.conn.execute("SELECT prune_audit_log(?)", (cutoff,))
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

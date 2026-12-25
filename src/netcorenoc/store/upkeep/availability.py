"""Availability's records: backups and drills as run, the thresholds, the server's role (ADR #540).

* **`backup_run`** is append-only (`migrations/0058_availability.sql`): what was backed up, what
  restore was rehearsed and how long it took, and whether the key files kept apart still open this
  database. The newest of each kind is what the overdue warnings compare against.
* **`backup_request`** (ADR #556): a backup or a restore drill asked for from the console, one row
  per kind, until the backup service takes it (`take_backup_request()`).
* **The thresholds** an admin sets are one JSON document in ``meta``, merged over the defaults, so
  a release that adds one keeps every value an admin already chose.
* **The server's role** — primary or standby, synchronous standbys, WAL archiving, replication
  slots — is read from the catalog views every role may read. What a view hides from a role
  without ``pg_monitor`` comes back as ``None``, said so, never as an error.
"""

from __future__ import annotations

import json
import math
from typing import Any

from netcorenoc.store.core.base import StoreBase

__all__ = [
    "BACKUP_KINDS",
    "DEFAULT_THRESHOLDS",
    "THRESHOLDS_KEY",
    "AvailabilityMixin",
    "merged_thresholds",
]

#: What a record is of: a logical backup (`pg_dump`), a physical one (`pg_basebackup`), a restore
#: rehearsed on a fresh host, and a check that the key files kept apart open this database.
BACKUP_KINDS = ("backup", "base_backup", "restore_drill", "key_check")
THRESHOLDS_KEY = "availability.thresholds"
#: Each with the reason it is that value. ``0`` turns a check off.
DEFAULT_THRESHOLDS: dict[str, float] = {
    "disk_pct": 85.0,  # the data filesystem: the spool, the vault, the logs
    "spool_pct": 50.0,  # of NETCORENOC_SPOOL_MAX_MB: half full is a backlog, not yet a refusal
    "backup_max_age_h": 26.0,  # a nightly backup, and two hours for one that runs long
    "drill_max_age_d": 92.0,  # a restore rehearsed each quarter (docs/runbook.md)
    "probe_max_age_s": 0.0,  # an outside monitor's last call; off until one is set up
}
#: The bounds an admin's value must fall in, per threshold (0 is always allowed: off).
BOUNDS: dict[str, tuple[float, float]] = {
    "disk_pct": (50.0, 99.0),
    "spool_pct": (5.0, 99.0),
    "backup_max_age_h": (1.0, 24.0 * 31),
    "drill_max_age_d": (7.0, 366.0),
    "probe_max_age_s": (60.0, 86_400.0),
}


def merged_thresholds(stored: str | None) -> dict[str, float]:
    """The defaults, with every stored value that is still a known, finite number over them."""
    out = dict(DEFAULT_THRESHOLDS)
    try:
        document = json.loads(stored) if stored else {}
    except ValueError:
        return out
    if isinstance(document, dict):
        for key, value in document.items():
            if key in out and isinstance(value, int | float) and math.isfinite(value):
                out[key] = float(value)
    return out


class AvailabilityMixin(StoreBase):
    async def record_backup_run(
        self,
        *,
        kind: str,
        tool: str,
        started_at: float,
        finished_at: float,
        ok: bool,
        size: int | None,
        detail: str,
        recorded_by: str,
        recorded_at: float,
    ) -> int:
        """Keep one backup, drill or key check as it ran; its id."""
        cur = await self.conn.execute(
            "INSERT INTO backup_run (kind, tool, started_at, finished_at, ok, bytes, detail, "
            "recorded_by, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
            (kind, tool, started_at, finished_at, ok, size, detail, recorded_by, recorded_at),
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def backup_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        """The newest records of every kind, newest first."""
        cur = await self.conn.execute(
            "SELECT id, kind, tool, started_at, finished_at, ok, bytes, detail, recorded_by "
            "FROM backup_run ORDER BY finished_at DESC, id DESC LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def last_good_runs(self) -> dict[str, dict[str, Any]]:
        """Per kind, the newest record that succeeded: what an overdue warning measures from."""
        cur = await self.conn.execute(
            "SELECT DISTINCT ON (kind) kind, tool, started_at, finished_at, bytes "
            "FROM backup_run WHERE ok ORDER BY kind, finished_at DESC, id DESC"
        )
        return {str(r["kind"]): dict(r) for r in await cur.fetchall()}

    async def request_backup(self, kind: str, by: str, at: float) -> bool:
        """Ask the backup service for a ``backup`` or a ``restore_drill`` (ADR #556); False when
        one of that kind already waits, untaken (asking twice is asking once)."""
        cur = await self.conn.execute(
            "INSERT INTO backup_request (kind, requested_by, requested_at) VALUES (?, ?, ?) "
            "ON CONFLICT (kind) DO UPDATE SET requested_by = EXCLUDED.requested_by, "
            "requested_at = EXCLUDED.requested_at, taken_at = NULL "
            "WHERE backup_request.taken_at IS NOT NULL",
            (kind, by, at),
        )
        return cur.rowcount == 1

    async def backup_requests(self) -> dict[str, dict[str, Any]]:
        """Per kind, the last request from the console: who, when, and when it was taken."""
        cur = await self.conn.execute(
            "SELECT kind, requested_by, requested_at, taken_at FROM backup_request ORDER BY kind"
        )
        return {str(r["kind"]): dict(r) for r in await cur.fetchall()}

    async def set_broker_silence(self, broker_id: int, seconds: int | None, at: float) -> bool:
        """A broker's silence alert (None: off); False when there is no such broker."""
        cur = await self.conn.execute(
            "UPDATE broker SET silence_alert_s = ?, updated_at = ? "
            "WHERE id = ? AND removed_at IS NULL",
            (seconds, at, broker_id),
        )
        return cur.rowcount == 1

    async def broker_intakes(self) -> list[dict[str, Any]]:
        """Per broker, how its traps arrive and when it last heard from its network."""
        cur = await self.conn.execute(
            "SELECT b.id, b.name, b.intake, b.enabled, b.is_default, b.silence_alert_s, "
            "b.proxy_seen_at, b.proxy_backlog, b.proxy_dropped, b.proxy_version, "
            "(SELECT MAX(n.last_seen) FROM ne n WHERE n.broker_id = b.id) AS last_trap "
            "FROM broker b WHERE b.removed_at IS NULL ORDER BY b.is_default DESC, b.name, b.id"
        )
        return [dict(r) for r in await cur.fetchall()]

    async def recent_trap_sources(self, since: float, limit: int = 500) -> list[dict[str, Any]]:
        """The elements heard from since ``since``, newest first: their address and broker."""
        cur = await self.conn.execute(
            "SELECT host(n.ip) AS ip, b.name AS broker FROM ne n "
            "JOIN broker b ON b.id = n.broker_id WHERE n.last_seen >= ? "
            "ORDER BY n.last_seen DESC LIMIT ?",
            (since, limit),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def database_role(self) -> dict[str, Any]:
        """The server this store writes to: its role, its standbys, its archiving, its slots.

        Every view here is readable by any role; one without ``pg_monitor`` sees its own rows of
        ``pg_stat_replication`` only, with the state columns empty — shown as unknown.

        A standby's lag is how far its replay trails. A WAL receiver (``pg_receivewal``, the backup)
        replays nothing, and its replay lag only grows; its lag is how far its flush to disk trails.
        A slot is a ``receiver``'s when what streams from it replays nothing: a WAL receiver's slot
        keeps WAL for a restore, a standby's only for the standby."""
        cur = await self.conn.execute(
            "SELECT pg_is_in_recovery() AS standby, current_setting('server_version') AS version, "
            "current_setting('synchronous_commit') AS synchronous_commit, "
            "current_setting('synchronous_standby_names') AS synchronous_standby_names, "
            "current_setting('archive_mode') AS archive_mode, "
            "current_setting('wal_level') AS wal_level, "
            "current_setting('summarize_wal') AS summarize_wal, "
            "pg_has_role(current_user, 'pg_monitor', 'USAGE') AS monitor"
        )
        row = await cur.fetchone()
        out: dict[str, Any] = dict(row) if row is not None else {}
        # The reader pool commits its side writes with synchronous_commit off (`store/core/db.py`);
        # what the traps are committed with is the writer's, read when it connected (ADR #556).
        out["synchronous_commit"] = self._db.writer_commit or out.get("synchronous_commit")
        out["replicas"] = await self._rows(
            "SELECT application_name AS name, state, sync_state, "
            "replay_lsn IS NOT NULL AS replays, EXTRACT(EPOCH FROM "
            "CASE WHEN replay_lsn IS NULL THEN flush_lag ELSE replay_lag END)::float8 AS lag_s "
            "FROM pg_stat_replication ORDER BY application_name"
        )
        archiver = await self._rows(
            "SELECT archived_count, failed_count, "
            "EXTRACT(EPOCH FROM last_archived_time)::float8 AS last_archived_at, "
            "EXTRACT(EPOCH FROM last_failed_time)::float8 AS last_failed_at FROM pg_stat_archiver"
        )
        out["archiver"] = archiver[0] if archiver else None
        out["slots"] = await self._rows(
            "SELECT slot_name AS name, slot_type AS type, active, wal_status, safe_wal_size, "
            "EXISTS (SELECT 1 FROM pg_stat_replication r WHERE r.pid = s.active_pid "
            "AND r.replay_lsn IS NULL) AS receiver FROM pg_replication_slots s ORDER BY slot_name"
        )
        return out

    async def in_recovery(self) -> bool:
        """Whether this connection's server is a standby: read-only, so not ready (ADR #540)."""
        cur = await self.conn.execute("SELECT pg_is_in_recovery()")
        row = await cur.fetchone()
        return bool(row[0]) if row is not None else False

    async def _rows(self, sql: str) -> list[dict[str, Any]]:
        cur = await self.conn.execute(sql)
        return [dict(r) for r in await cur.fetchall()]

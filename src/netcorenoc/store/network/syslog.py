"""The syslog lines that are no alarm, kept beside the element that wrote them (ADR #606).

The same line written again the same day is one row with a count: a device in a loop writes one
sentence a thousand times, and an operator reads it once. What is kept is bounded twice — by the
history's own retention, and by a number of rows for each broker, the oldest going first.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence
from typing import Any

from netcorenoc.ingest.wire.events import QuarantinedPacket, SyslogLine
from netcorenoc.store.core.base import StoreBase
from netcorenoc.store.core.db import Connection

__all__ = ["MAX_ROWS", "SyslogMixin", "overflow"]

#: How long before a situation's first alarm, and after its last one, what was written counts.
AROUND_S = 900.0
#: The most rows kept for one broker.
MAX_ROWS = 200_000

_COLUMNS = "id, broker_id, device, severity, facility, program, text, n, first_at, last_at"


class SyslogMixin(StoreBase):
    async def set_aside(self, item: QuarantinedPacket | SyslogLine) -> None:
        """What arrived and is no trap: a packet nobody could read, or a line to keep."""
        if isinstance(item, QuarantinedPacket):
            await self.quarantine_packet(item)  # type: ignore[attr-defined]
        elif item.keep:
            digest = hashlib.blake2b(item.text.encode("utf-8", "replace"), digest_size=16).digest()
            await self.conn.execute(
                "INSERT INTO syslog_line (broker_id, device, day, digest, severity, facility, "
                "program, text, first_at, last_at) "
                "VALUES (?, ?, (to_timestamp(?::float8) AT TIME ZONE 'UTC')::date, ?, ?, ?, ?, ?, "
                "?, ?) ON CONFLICT (broker_id, device, day, digest) DO UPDATE SET "
                "n = syslog_line.n + 1, last_at = greatest(syslog_line.last_at, excluded.last_at)",
                (
                    item.broker,
                    item.device,
                    item.ts,
                    digest,
                    item.severity,
                    item.facility,
                    item.program.replace("\x00", ""),
                    item.text.replace("\x00", ""),
                    item.ts,
                    item.ts,
                ),
            )

    async def syslog_of(
        self,
        devices: Sequence[tuple[int, str]],
        *,
        since: float = 0.0,
        until: float | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """The lines of these devices — ``(broker, address)`` each — newest first."""
        if not devices:
            return []
        cur = await self.conn.execute(
            f"SELECT {_COLUMNS} FROM syslog_line WHERE (broker_id, device) IN "  # nosec B608
            "(SELECT * FROM unnest(?::integer[], ?::text[])) AND last_at >= ? "
            "AND (?::timestamptz IS NULL OR first_at <= ?) ORDER BY last_at DESC, id DESC LIMIT ?",
            (
                [int(broker) for broker, _ in devices],
                [str(device) for _, device in devices],
                since,
                until,
                until,
                limit,
            ),
        )
        return await self._named(await cur.fetchall())

    async def syslog_recent(self, broker_id: int, limit: int = 50) -> list[dict[str, Any]]:
        """A broker's newest lines, whichever device wrote them."""
        cur = await self.conn.execute(
            f"SELECT {_COLUMNS} FROM syslog_line WHERE broker_id = ? "  # nosec B608 - names
            "ORDER BY last_at DESC, id DESC LIMIT ?",
            (broker_id, limit),
        )
        return await self._named(await cur.fetchall())

    async def _named(self, rows: Sequence[Any]) -> list[dict[str, Any]]:
        """The lines, each with the name its device goes by here, or None."""
        lines = [dict(row) for row in rows]
        cur = await self.conn.execute(
            "SELECT n.broker_id, host(n.ip) AS device, l.label FROM ne n "  # nosec B608 - literal
            + self._label_join("l", "ne", "n.id")
            + "WHERE n.broker_id = ANY(?::integer[]) AND host(n.ip) = ANY(?::text[])",
            (sorted({n["broker_id"] for n in lines}), sorted({n["device"] for n in lines})),
        )
        names = {(r["broker_id"], r["device"]): r["label"] for r in await cur.fetchall()}
        return [{**line, "name": names.get((line["broker_id"], line["device"]))} for line in lines]

    async def syslog_around(
        self, situation_id: int, visible: Callable[[int], bool], now: float
    ) -> list[dict[str, Any]] | None:
        """What the situation's elements wrote from :data:`AROUND_S` before its first alarm to as
        long after its last one, oldest first; None when none of them is ``visible``."""
        seen = [d for d in await self._devices(situation_id) if visible(int(d["ne_id"]))]
        if not seen:  # a situation holds at least one alarm: none is no situation
            return None
        lines = await self.syslog_of(
            [(int(d["broker_id"]), str(d["ip"])) for d in seen],
            since=min(float(d["first_seen"]) for d in seen) - AROUND_S,
            until=min(max(float(d["last_seen"]) for d in seen) + AROUND_S, now),
        )
        return lines[::-1]

    async def _devices(self, situation_id: int) -> list[dict[str, Any]]:
        """The devices with an alarm in the situation, and when each one's began and was last
        seen."""
        cur = await self.conn.execute(
            "SELECT n.id AS ne_id, n.broker_id, n.ip, min(a.first_seen) AS first_seen, "
            "max(a.last_seen) AS last_seen FROM situation_alarm sa JOIN alarm a ON a.id = "
            "sa.alarm_id JOIN ne n ON n.id = a.ne_id WHERE sa.situation_id = ? "
            "GROUP BY n.id, n.broker_id, n.ip ORDER BY n.id",
            (situation_id,),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def next_syslog_message(self) -> int:
        """A number no message of any broker had before: it is part of its alarm's OID."""
        cur = await self.conn.execute(
            "INSERT INTO meta (key, value) VALUES ('syslog.message', '1') ON CONFLICT (key) DO "
            "UPDATE SET value = (meta.value::integer + 1)::text RETURNING value"
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])


async def overflow(conn: Connection, limit: int) -> int:
    """Delete at most ``limit`` of the oldest rows past :data:`MAX_ROWS` in some broker."""
    cur = await conn.execute(
        "DELETE FROM syslog_line WHERE id IN (SELECT l.id FROM broker b CROSS JOIN LATERAL "
        "(SELECT id FROM syslog_line WHERE broker_id = b.id ORDER BY last_at DESC, id DESC "
        "OFFSET ?) l LIMIT ?)",
        (MAX_ROWS, limit),
    )
    return int(cur.rowcount)

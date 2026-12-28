"""Each broker's own access to its devices, and with whom it is shared (ADRs #612, #613).

A list never carries the sealed value: it is read by the one method that opens it for a reading.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from typing import Any

from netcorenoc.store.core.base import StoreBase

__all__ = ["AccessMixin"]

_SHOWN = (
    "x.id, x.ref, x.broker_id, x.name, x.kind, x.host, x.port, x.protocol_version, x.about, "
    "x.enabled, x.version, x.created_at, x.created_by, x.updated_at, x.updated_by, x.used_at"
)
#: The access ``x`` is for the element ``n``.
_READS = "n.ip::inet <<= x.host::inet"
#: Agreed on both sides, and with the customer the broker has now.
_SHARED = (
    "h.offered_at IS NOT NULL AND h.taken_at IS NOT NULL "
    "AND h.organization_id = b.organization_id AND b.enabled"
)


class AccessMixin(StoreBase):
    async def broker_accesses(self, broker_id: int) -> list[dict[str, Any]]:
        """A broker's, with how many of its elements each is for."""
        cur = await self.conn.execute(
            f"SELECT {_SHOWN}, (SELECT COUNT(*) FROM ne n WHERE n.broker_id = x.broker_id "  # nosec B608 - fixed text
            f"AND {_READS}) AS elements FROM broker_access x WHERE x.broker_id = ? "
            "ORDER BY x.kind = 'gnmi', masklen(x.host::inet) DESC, x.id",
            (broker_id,),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def broker_access(self, broker_id: int, access_id: int) -> dict[str, Any] | None:
        cur = await self.conn.execute(
            f"SELECT {_SHOWN}, x.sealed FROM broker_access x "  # nosec B608 - fixed text
            "WHERE x.broker_id = ? AND x.id = ?",
            (broker_id, access_id),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def broker_access_sealed(
        self, broker_id: int, kinds: Collection[str]
    ) -> list[dict[str, Any]]:
        """What a reading opens: the enabled ones of these kinds, the narrowest network first."""
        cur = await self.conn.execute(
            f"SELECT {_SHOWN}, x.sealed FROM broker_access x "  # nosec B608 - fixed text
            "WHERE x.broker_id = ? AND x.enabled AND x.kind = ANY(?) "
            "ORDER BY masklen(x.host::inet) DESC, x.id",
            (broker_id, sorted(kinds)),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def add_broker_access(self, row: Mapping[str, Any], now: float, by: str) -> int:
        cur = await self.conn.execute(
            "INSERT INTO broker_access (ref, broker_id, name, kind, host, port, protocol_version, "
            "about, sealed, enabled, created_at, created_by, updated_at, updated_by) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
            (
                *(row[c] for c in ("ref", "broker_id", "name", "kind", "host", "port")),
                *(row[c] for c in ("protocol_version", "about", "sealed", "enabled")),
                *(now, by, now, by),
            ),
        )
        made = await cur.fetchone()
        assert made is not None
        return int(made[0])

    async def change_broker_access(self, row: Mapping[str, Any], now: float, by: str) -> bool:
        """Write it back as it is now, unless somebody else did since it was read."""
        cur = await self.conn.execute(
            "UPDATE broker_access SET name = ?, host = ?, port = ?, protocol_version = ?, "
            "about = ?, sealed = ?, enabled = ?, version = version + 1, updated_at = ?, "
            "updated_by = ? WHERE id = ? AND version = ?",
            (
                *(row[c] for c in ("name", "host", "port", "protocol_version", "about")),
                *(row["sealed"], row["enabled"], now, by, row["id"], row["version"]),
            ),
        )
        return bool(cur.rowcount)

    async def drop_broker_access(self, broker_id: int, access_id: int) -> bool:
        cur = await self.conn.execute(
            "DELETE FROM broker_access WHERE broker_id = ? AND id = ?", (broker_id, access_id)
        )
        return bool(cur.rowcount)

    async def broker_access_used(self, ids: Collection[int], now: float) -> None:
        """A device answered to these. Written at most once a minute each."""
        if ids:
            await self.conn.execute(
                "UPDATE broker_access SET used_at = ? "
                "WHERE id = ANY(?) AND (used_at IS NULL OR used_at < ?)",
                (now, sorted(ids), now - 60.0),
            )

    # -- the NOC of its customer, reading through it (ADR #613) -----------------------------------

    async def broker_share(self, broker_id: int) -> dict[str, Any]:
        """What each side says. A share agreed with a customer the broker no longer has is none."""
        cur = await self.conn.execute(
            "SELECT b.id AS broker_id, b.name, b.intake, b.organization_id, o.name AS customer, "
            "h.offered_at, COALESCE(h.offered_by, '') AS offered_by, h.taken_at, "
            "COALESCE(h.taken_by, '') AS taken_by, "
            f"COALESCE({_SHARED}, false) AS on "  # nosec B608 - fixed text
            "FROM broker b JOIN organization o ON o.id = b.organization_id "
            "LEFT JOIN broker_share h ON h.broker_id = b.id "
            "AND h.organization_id = b.organization_id WHERE b.id = ?",
            (broker_id,),
        )
        row = await cur.fetchone()
        return dict(row) if row else {}

    async def share_broker(self, broker_id: int, side: str, on: bool, now: float, by: str) -> None:
        """One side's word: ``offered`` (the broker's) or ``taken`` (the NOC's). What was agreed
        with another customer is forgotten first."""
        assert side in ("offered", "taken")
        await self.conn.execute(
            "DELETE FROM broker_share h USING broker b "
            "WHERE h.broker_id = ? AND b.id = h.broker_id "
            "AND h.organization_id <> b.organization_id",
            (broker_id,),
        )
        await self.conn.execute(
            f"INSERT INTO broker_share (broker_id, organization_id, {side}_at, {side}_by) "  # nosec B608 - one of two literals
            "SELECT id, organization_id, ?, ? FROM broker WHERE id = ? "
            f"ON CONFLICT (broker_id) DO UPDATE SET {side}_at = excluded.{side}_at, "
            f"{side}_by = excluded.{side}_by",
            (now if on else None, by if on else "", broker_id),
        )

    async def customer_brokers(self, organization_id: int) -> list[dict[str, Any]]:
        """A customer's brokers as its NOC sees them: what each reads with, by kind, and the share.
        Neither an address nor who it signs in as."""
        cur = await self.conn.execute(
            "SELECT b.id, b.name, b.intake, b.enabled, h.offered_at, h.offered_by, h.taken_at, "
            f"h.taken_by, COALESCE({_SHARED}, false) AS on, "  # nosec B608 - fixed text
            "(SELECT COUNT(*) FROM ne n WHERE n.broker_id = b.id "
            "AND COALESCE(n.organization_id, b.organization_id) = b.organization_id) AS elements, "
            "(SELECT COUNT(*) FROM ne n WHERE n.broker_id = b.id "
            "AND COALESCE(n.organization_id, b.organization_id) = b.organization_id "
            "AND EXISTS (SELECT 1 FROM broker_access x WHERE x.broker_id = b.id AND x.enabled "
            f"AND x.kind <> 'gnmi' AND {_READS})) AS readable, "
            "ARRAY(SELECT DISTINCT x.kind FROM broker_access x WHERE x.broker_id = b.id "
            "AND x.enabled ORDER BY 1) AS kinds "
            "FROM broker b LEFT JOIN broker_share h ON h.broker_id = b.id "
            "AND h.organization_id = b.organization_id "
            "WHERE b.organization_id = ? ORDER BY b.id",
            (organization_id,),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def lending_broker(self, ip: str, organizations: Sequence[int]) -> dict[str, Any] | None:
        """The broker through which the NOC of one of these customers may read this device: the
        device is that customer's, in a broker of that customer's, and both sides agreed."""
        cur = await self.conn.execute(
            "SELECT b.id, b.name, b.intake, b.organization_id, n.id AS ne_id FROM ne n "
            "JOIN broker b ON b.id = n.broker_id JOIN broker_share h ON h.broker_id = b.id "
            f"WHERE n.ip = ? AND {_SHARED} AND b.organization_id = ANY(?) "  # nosec B608
            "AND COALESCE(n.organization_id, b.organization_id) = b.organization_id "
            "AND EXISTS (SELECT 1 FROM broker_access x WHERE x.broker_id = b.id AND x.enabled "
            f"AND x.kind <> 'gnmi' AND {_READS}) ORDER BY b.id LIMIT 2",
            (ip, sorted(organizations)),
        )
        found = [dict(r) for r in await cur.fetchall()]
        return found[0] if len(found) == 1 else None  # the same address twice: whose is not known

    # -- the collector beside it (gNMI) -----------------------------------------------------------

    async def broker_collector(self, broker_id: int) -> dict[str, Any] | None:
        cur = await self.conn.execute(
            "SELECT created_at, created_by, seen_at, seen_from, targets "
            "FROM broker_collector WHERE broker_id = ?",
            (broker_id,),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def collector_hashes(self) -> list[tuple[int, str, bool]]:
        cur = await self.conn.execute(
            "SELECT c.broker_id, c.token_hash, b.enabled FROM broker_collector c "
            "JOIN broker b ON b.id = c.broker_id ORDER BY c.broker_id"
        )
        return [(int(r[0]), str(r[1]), bool(r[2])) for r in await cur.fetchall()]

    async def set_broker_collector(
        self, broker_id: int, token_hash: str | None, now: float, by: str
    ) -> None:
        """A new token, which ends the one before; ``None``: no collector."""
        await self.conn.execute("DELETE FROM broker_collector WHERE broker_id = ?", (broker_id,))
        if token_hash is not None:
            await self.conn.execute(
                "INSERT INTO broker_collector (broker_id, token_hash, created_at, created_by) "
                "VALUES (?, ?, ?, ?)",
                (broker_id, token_hash, now, by),
            )

    async def collector_seen(self, broker_id: int, now: float, address: str, targets: int) -> None:
        await self.conn.execute(
            "UPDATE broker_collector SET seen_at = ?, seen_from = ?, targets = ? "
            "WHERE broker_id = ?",
            (now, address[:64], targets, broker_id),
        )

    async def broker_devices(self, broker_id: int) -> list[str]:
        """The addresses of a broker's elements."""
        cur = await self.conn.execute(
            "SELECT ip FROM ne WHERE broker_id = ? ORDER BY id", (broker_id,)
        )
        return [str(r[0]) for r in await cur.fetchall()]

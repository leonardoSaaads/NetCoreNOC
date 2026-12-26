"""The destinations: what each is, what it hears, and how it has been doing (ADR #579).

Storage only. What a kind's settings must be is `engine/integrations/catalogue.py`; a secret is
sealed before it comes here and opened after it leaves, never in between.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from netcorenoc.store.core.base import StoreBase

_ALL = (
    "id, ref, kind, name, config, place, events, min_priority, customers, names, enabled, "
    "enabled_at, next_at, failures, error, error_at, sent_at, version, created_at, created_by, "
    "updated_at, updated_by"
)
#: What a person sets, and where it then lands, as the table names them.
_SET = ("name", "config", "place", "events", "min_priority", "customers", "names")


def _read(row: Any) -> dict[str, Any]:
    out = dict(row)
    out["config"] = json.loads(out["config"])
    return out


class IntegrationMixin(StoreBase):
    async def integrations(self, *, enabled: bool = False) -> list[dict[str, Any]]:
        """Every destination, or only those switched on. A secret is never among the columns."""
        cur = await self.conn.execute(
            f"SELECT {_ALL} FROM integration "  # nosec B608 - literals
            f"{'WHERE enabled ' if enabled else ''}ORDER BY lower(name), id"
        )
        return [_read(r) for r in await cur.fetchall()]

    async def integration(self, integration_id: int) -> dict[str, Any] | None:
        """One destination with its sealed secret, for whoever is about to use it."""
        cur = await self.conn.execute(
            f"SELECT {_ALL}, sealed FROM integration WHERE id = ?",  # nosec B608 - literals
            (integration_id,),
        )
        row = await cur.fetchone()
        return _read(row) if row else None

    async def integration_named(self, name: str) -> int | None:
        cur = await self.conn.execute(
            "SELECT id FROM integration WHERE lower(name) = lower(?)", (name,)
        )
        row = await cur.fetchone()
        return int(row[0]) if row else None

    async def integration_add(
        self, ref: str, kind: str, sealed: str, fields: Mapping[str, Any], now: float, actor: str
    ) -> int:
        cur = await self.conn.execute(
            f"INSERT INTO integration (ref, kind, sealed, {', '.join(_SET)}, "  # nosec B608
            "enabled_at, created_at, created_by, updated_at, updated_by) "
            f"VALUES (?, ?, ?, {', '.join('?' for _ in _SET)}, ?, ?, ?, ?, ?) RETURNING id",
            (ref, kind, sealed, *(fields[n] for n in _SET), now, now, actor, now, actor),
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def integration_change(
        self,
        integration_id: int,
        version: int,
        fields: Mapping[str, Any],
        sealed: str | None,
        now: float,
        actor: str,
    ) -> bool:
        """What a person changed, if nobody else did meanwhile; what waits is tried at once."""
        cur = await self.conn.execute(
            f"UPDATE integration SET {', '.join(f'{n} = ?' for n in _SET)}, "  # nosec B608
            "sealed = COALESCE(?, sealed), version = version + 1, next_at = NULL, failures = 0, "
            "error = NULL, error_at = NULL, updated_at = ?, updated_by = ? "
            "WHERE id = ? AND version = ? RETURNING id",
            (*(fields[n] for n in _SET), sealed, now, actor, integration_id, version),
        )
        return await cur.fetchone() is not None

    async def integration_switch(
        self, integration_id: int, enabled: bool, now: float, actor: str
    ) -> bool:
        """On or off; on counts from now. False when it already was, or is not there."""
        cur = await self.conn.execute(
            "UPDATE integration SET enabled = ?, enabled_at = CASE WHEN ? THEN ? ELSE enabled_at "
            "END, next_at = NULL, failures = 0, error = NULL, error_at = NULL, updated_at = ?, "
            "updated_by = ? WHERE id = ? AND enabled <> ? RETURNING id",
            (enabled, enabled, now, now, actor, integration_id, enabled),
        )
        return await cur.fetchone() is not None

    async def integration_remove(self, integration_id: int) -> None:
        """With everything it was going to say and has said."""
        await self.conn.execute("DELETE FROM integration WHERE id = ?", (integration_id,))

    async def integration_moved(
        self, integration_id: int, version: int, config: Mapping[str, str]
    ) -> None:
        """The other side gave the destination another address; a person's change since wins."""
        await self.conn.execute(
            "UPDATE integration SET config = ? WHERE id = ? AND version = ?",
            (dict(config), integration_id, version),
        )

    async def integration_did_well(self, integration_id: int, sent_at: float | None = None) -> None:
        """The other side answered: what waits is tried at once. A test is no notice sent."""
        await self.conn.execute(
            "UPDATE integration SET sent_at = COALESCE(?, sent_at), next_at = NULL, failures = 0, "
            "error = NULL, error_at = NULL WHERE id = ?",
            (sent_at, integration_id),
        )

    async def integration_failed(
        self, integration_id: int, error: str, now: float, next_at: float
    ) -> None:
        await self.conn.execute(
            "UPDATE integration SET failures = failures + 1, error = ?, "
            "error_at = COALESCE(error_at, ?), next_at = ? WHERE id = ?",
            (error[:400], now, next_at, integration_id),
        )

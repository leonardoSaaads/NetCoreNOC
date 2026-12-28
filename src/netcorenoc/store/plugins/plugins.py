"""The plugins: whose each is, what it says, who trusted it, how it has been doing (ADR #579).

Storage only. What a document may say is `engine/plugins/manifest.py`; a secret is sealed before it
comes here and opened after it leaves, never in between.

**Every read a person's request makes names the customer** (:meth:`PluginMixin.customer_plugin`): a
number that is another customer's plugin finds nothing. Only the loop, which serves them all, reads
one by its number alone.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from netcorenoc.store.core.base import StoreBase

_ALL = (
    "id, ref, organization_id, place, handle, name, document, config, tools, released, inside, "
    "editors, digest, trusted_digest, trusted_at, trusted_by, enabled, enabled_at, cursor, "
    "next_at, failures, error, error_at, used_at, stock, version, created_at, created_by, "
    "updated_at, updated_by, sealed, "
    "(SELECT o.name FROM organization o WHERE o.id = plugin.organization_id) AS customer"
)
#: What a change to a plugin may set, as the table names it.
_SET = frozenset(
    {"name", "handle", "document", "config", "sealed", "tools", "released", "inside", "editors"}
    | {"digest"}
)
#: On, and what it says now is what somebody said yes to.
_LIVE = "enabled AND trusted_digest = digest"


def _read(row: Any) -> dict[str, Any]:
    out = dict(row)
    for name in ("config", "tools", "stock"):
        out[name] = json.loads(out[name]) if out[name] else None
    return out


class PluginMixin(StoreBase):
    # -- what a person's request reads ---------------------------------------------------------

    async def customer_plugins(self, customer_id: int) -> list[dict[str, Any]]:
        cur = await self.conn.execute(
            f"SELECT {_ALL} FROM plugin WHERE organization_id = ? "  # nosec B608 - literals
            "ORDER BY lower(name), id",
            (customer_id,),
        )
        return [_read(r) for r in await cur.fetchall()]

    async def customer_plugin(self, customer_id: int, plugin_id: int) -> dict[str, Any] | None:
        cur = await self.conn.execute(
            f"SELECT {_ALL} FROM plugin WHERE organization_id = ? AND id = ?",  # nosec B608
            (customer_id, plugin_id),
        )
        row = await cur.fetchone()
        return _read(row) if row else None

    async def customer_plugin_called(self, customer_id: int, handle: str) -> dict[str, Any] | None:
        """The one of this customer's plugins a routine or an agent calls ``handle``."""
        cur = await self.conn.execute(
            f"SELECT {_ALL} FROM plugin WHERE organization_id = ? AND handle = ?",  # nosec B608
            (customer_id, handle),
        )
        row = await cur.fetchone()
        return _read(row) if row else None

    # -- what the loop reads -------------------------------------------------------------------

    async def plugin(self, plugin_id: int) -> dict[str, Any] | None:
        cur = await self.conn.execute(
            f"SELECT {_ALL} FROM plugin WHERE id = ?",  # nosec B608 - literals
            (plugin_id,),
        )
        row = await cur.fetchone()
        return _read(row) if row else None

    async def plugin_live(self, plugin_id: int) -> dict[str, Any] | None:
        cur = await self.conn.execute(
            f"SELECT {_ALL} FROM plugin WHERE id = ? AND {_LIVE}",  # nosec B608 - literals
            (plugin_id,),
        )
        row = await cur.fetchone()
        return _read(row) if row else None

    async def plugins_live(self, due: float | None = None) -> list[dict[str, Any]]:
        """The plugins that are on; with ``due``, those that are not waiting then."""
        cur = await self.conn.execute(
            f"SELECT {_ALL} FROM plugin WHERE {_LIVE} "  # nosec B608 - literals
            "AND (?::timestamptz IS NULL OR next_at IS NULL OR next_at <= ?) ORDER BY id",
            (due, due),
        )
        return [_read(r) for r in await cur.fetchall()]

    async def plugins_health(self) -> list[dict[str, Any]]:
        """Every plugin that is on, with its customer's name and the error it is in, if any: the
        appliance's own watch, which no customer reads."""
        cur = await self.conn.execute(
            "SELECT p.name, p.error, p.error_at, o.name AS customer FROM plugin p "
            "JOIN organization o ON o.id = p.organization_id "
            "WHERE p.enabled AND p.trusted_digest = p.digest ORDER BY p.error_at, p.id"
        )
        return [dict(r) for r in await cur.fetchall()]

    # -- what a person changes -----------------------------------------------------------------

    async def plugin_add(
        self, customer_id: int, fields: Mapping[str, Any], now: float, actor: str
    ) -> int | None:
        """A new plugin, off and trusted by nobody; None when the handle is taken."""
        names = sorted(fields)
        assert set(names) <= _SET | {"ref", "place"}
        cur = await self.conn.execute(
            f"INSERT INTO plugin (organization_id, {', '.join(names)}, "  # nosec B608 - checked
            "created_at, created_by, updated_at, updated_by) "
            f"VALUES (?, {', '.join('?' for _ in names)}, ?, ?, ?, ?) "
            "ON CONFLICT (organization_id, handle) DO NOTHING RETURNING id",
            (customer_id, *(fields[n] for n in names), now, actor, now, actor),
        )
        row = await cur.fetchone()
        return int(row[0]) if row else None

    async def plugin_change(
        self,
        customer_id: int,
        plugin_id: int,
        version: int,
        fields: Mapping[str, Any],
        now: float,
        actor: str,
    ) -> bool:
        """What a person changed, if nobody else did meanwhile; what waits is tried at once. A
        change to what was trusted switches it off, in the same statement."""
        names = sorted(fields)
        assert names and set(names) <= _SET
        digest = fields.get("digest")
        cur = await self.conn.execute(
            f"UPDATE plugin SET {', '.join(f'{n} = ?' for n in names)}, "  # nosec B608 - checked
            "enabled = enabled AND trusted_digest = COALESCE(?, digest), version = version + 1, "
            "next_at = NULL, failures = 0, error = NULL, error_at = NULL, updated_at = ?, "
            "updated_by = ? WHERE organization_id = ? AND id = ? AND version = ? RETURNING id",
            (*(fields[n] for n in names), digest, now, actor, customer_id, plugin_id, version),
        )
        return await cur.fetchone() is not None

    async def plugin_trust(
        self,
        customer_id: int,
        plugin_id: int,
        digest: str,
        tools: Mapping[str, Any],
        released: list[str],
        now: float,
        actor: str,
    ) -> bool:
        """Somebody said yes to exactly ``digest``: trusted and on. False when it is no longer
        that."""
        cur = await self.conn.execute(
            "UPDATE plugin SET trusted_digest = digest, trusted_at = ?, trusted_by = ?, "
            "tools = ?, released = ?, enabled_at = CASE WHEN enabled THEN enabled_at ELSE ? END, "
            "enabled = true, version = version + 1, next_at = NULL, failures = 0, error = NULL, "
            "error_at = NULL WHERE organization_id = ? AND id = ? AND digest = ? RETURNING id",
            (now, actor, dict(tools), released, now, customer_id, plugin_id, digest),
        )
        return await cur.fetchone() is not None

    async def plugin_switch(
        self, customer_id: int, plugin_id: int, enabled: bool, now: float, actor: str
    ) -> bool:
        """On or off; on counts from now, and only what is trusted goes on."""
        cur = await self.conn.execute(
            "UPDATE plugin SET enabled = ?, enabled_at = CASE WHEN ? THEN ? ELSE enabled_at END, "
            "next_at = NULL, failures = 0, error = NULL, error_at = NULL, updated_at = ?, "
            "updated_by = ?, version = version + 1 WHERE organization_id = ? AND id = ? "
            "AND enabled <> ? AND (NOT ? OR trusted_digest = digest) RETURNING id",
            (enabled, enabled, now, now, actor, customer_id, plugin_id, enabled, enabled),
        )
        return await cur.fetchone() is not None

    async def plugin_remove(self, customer_id: int, plugin_id: int) -> bool:
        """With its secrets, everything it was going to say, all it said and the cables it brought;
        its circuits stay in the customer's book."""
        cur = await self.conn.execute(
            "DELETE FROM plugin WHERE organization_id = ? AND id = ? RETURNING id",
            (customer_id, plugin_id),
        )
        if await cur.fetchone() is None:
            return False
        await self.conn.execute(
            "DELETE FROM element_link WHERE source = ?", (f"plugin:{plugin_id}",)
        )
        return True

    # -- how it is doing -----------------------------------------------------------------------

    async def plugin_moved(self, plugin_id: int, version: int, config: Mapping[str, Any]) -> None:
        """The other side gave a setting another value: what was there is no longer there to
        update. A person's change since wins."""
        cur = await self.conn.execute(
            "UPDATE plugin SET config = ?, next_at = NULL WHERE id = ? AND version = ? "
            "RETURNING id",
            (dict(config), plugin_id, version),
        )
        if await cur.fetchone() is not None:
            await self.conn.execute("DELETE FROM plugin_memo WHERE plugin_id = ?", (plugin_id,))

    async def plugin_did_well(self, plugin_id: int, now: float) -> None:
        """The other side answered: what waits is tried at once."""
        await self.conn.execute(
            "UPDATE plugin SET used_at = ?, next_at = NULL, failures = 0, error = NULL, "
            "error_at = NULL WHERE id = ?",
            (now, plugin_id),
        )

    async def plugin_failed(self, plugin_id: int, error: str, now: float, next_at: float) -> None:
        await self.conn.execute(
            "UPDATE plugin SET failures = failures + 1, error = ?, "
            "error_at = COALESCE(error_at, ?), next_at = ? WHERE id = ?",
            (error[:400], now, next_at, plugin_id),
        )

    async def plugin_heard(self, plugin_id: int, version: int, cursor: str | None = None) -> bool:
        """It was read, up to ``cursor`` when it has one; False when somebody changed or stopped it
        meanwhile. That it hears does not mean it can speak: while something waits to be told, its
        error stays."""
        fine = (
            "NOT EXISTS (SELECT 1 FROM plugin_delivery d WHERE d.plugin_id = plugin.id "
            "AND d.status = 'waiting')"
        )
        cur = await self.conn.execute(
            f"UPDATE plugin SET cursor = COALESCE(?, cursor), "  # nosec B608 - literals
            f"failures = CASE WHEN {fine} THEN 0 ELSE failures END, "
            f"error = CASE WHEN {fine} THEN NULL ELSE error END, "
            f"error_at = CASE WHEN {fine} THEN NULL ELSE error_at END "
            f"WHERE id = ? AND version = ? AND {_LIVE} RETURNING id",
            (cursor, plugin_id, version),
        )
        return await cur.fetchone() is not None

    # -- what the other side called things -----------------------------------------------------

    async def plugin_remember(
        self, plugin_id: int, situation_id: int, saved: Mapping[str, str], now: float
    ) -> None:
        for name, value in saved.items():
            await self.conn.execute(
                "INSERT INTO plugin_memo (plugin_id, situation_id, name, value, at) "
                "SELECT id, ?, ?, ?, ? FROM plugin WHERE id = ? "
                "ON CONFLICT (plugin_id, name, value, situation_id) DO NOTHING",
                (situation_id, name, value, now, plugin_id),
            )

    async def plugin_kept(self, plugin_id: int, situation_id: int) -> dict[str, str]:
        """What it remembers of a case: the first value of each name."""
        cur = await self.conn.execute(
            "SELECT DISTINCT ON (name) name, value FROM plugin_memo "
            "WHERE situation_id = ? AND plugin_id = ? ORDER BY name, id",
            (situation_id, plugin_id),
        )
        return {str(r["name"]): str(r["value"]) for r in await cur.fetchall()}

    async def plugin_memo_case(self, plugin_id: int, name: str, value: str) -> int | None:
        """The case it remembers ``value`` of, as ``name``."""
        cur = await self.conn.execute(
            "SELECT situation_id FROM plugin_memo WHERE plugin_id = ? AND name = ? AND value = ? "
            "ORDER BY id DESC LIMIT 1",
            (plugin_id, name, value),
        )
        row = await cur.fetchone()
        return int(row[0]) if row else None

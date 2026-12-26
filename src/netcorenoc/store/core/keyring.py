"""What a key rotation reads and rewrites (ADR #544): every value sealed under a key, by column.

`engine/operate/rekey.py` decides what to re-seal and how; this module holds the statements. The
columns are named here, in a fixed table — never from input — and a value is rewritten only while
it is still the one that was read: the appliance keeps running beside a rotation, and a value it
changed meanwhile is already sealed under the key in use.
"""

from __future__ import annotations

from typing import Any

from netcorenoc.store.core.base import StoreBase

__all__ = ["SEALED_COLUMNS", "KeyringMixin"]

#: ``name: (table, key column, sealed column)`` — every column a key seals, but `meta`'s documents
#: (`meta_sealed`) and the audit log, which is append-only (`audit_seal.py`). A login challenge's
#: secret lives five minutes and is left to expire.
SEALED_COLUMNS: dict[str, tuple[str, str, str]] = {
    "app_user.email": ("app_user", "id", "email"),
    "app_user.display_name": ("app_user", "id", "display_name"),
    "app_user.summary": ("app_user", "id", "summary"),
    "user_avatar.image": ("user_avatar", "user_id", "image"),
    "app_user.totp": ("user_second_factor", "user_id", "secret"),
    "noc_secret.sealed": ("noc_secret", "id", "sealed"),
    "noc_agent.token": ("noc_agent", "id", "token_sealed"),
    "noc_agent.webhook": ("noc_agent", "id", "webhook_key_sealed"),
    "plugin.sealed": ("plugin", "id", "sealed"),
}


def _text(value: Any) -> str:
    """A sealed value as text: `user_avatar.image` keeps its token as bytes."""
    return bytes(value).decode("ascii") if isinstance(value, bytes | memoryview) else str(value)


class KeyringMixin(StoreBase):
    async def sealed_page(self, name: str, after: int, limit: int) -> list[tuple[int, str]]:
        """``(key, sealed text)`` of the next ``limit`` rows of column ``name`` past ``after``."""
        table, key, column = SEALED_COLUMNS[name]
        cur = await self.conn.execute(
            f"SELECT {key} AS k, {column} AS v FROM {table} "  # nosec B608 - SEALED_COLUMNS
            f"WHERE {column} IS NOT NULL AND {key} > ? ORDER BY {key} LIMIT ?",
            (after, limit),
        )
        return [(int(r["k"]), _text(r["v"])) for r in await cur.fetchall()]

    async def reseal(self, name: str, row: int, old: str, new: str) -> bool:
        """Replace ``old`` by ``new`` in column ``name`` of row ``row`` — if it still holds ``old``.
        The caller commits."""
        table, key, column = SEALED_COLUMNS[name]
        binary = name == "user_avatar.image"
        given: tuple[Any, ...] = (
            (new.encode("ascii"), row, old.encode("ascii")) if binary else (new, row, old)
        )
        cur = await self.conn.execute(
            f"UPDATE {table} SET {column} = ? "  # nosec B608 - SEALED_COLUMNS
            f"WHERE {key} = ? AND {column} = ? RETURNING {key}",
            given,
        )
        return await cur.fetchone() is not None

    async def reseal_email(self, row: int, old: str, new: str, index: str | None) -> bool:
        """`reseal` for an address, with its lookup digest under the key in use."""
        cur = await self.conn.execute(
            "UPDATE app_user SET email = ?, email_index = ? WHERE id = ? AND email = ? "
            "RETURNING id",
            (new, index, row, old),
        )
        return await cur.fetchone() is not None

    async def noc_secret_bindings(self, ids: list[int]) -> dict[int, dict[str, Any]]:
        """What each credential's seal is bound to (`kinds.binding`), by id."""
        cur = await self.conn.execute(
            "SELECT id, ref, kind, host, port, protocol_version, access_level FROM noc_secret "
            "WHERE id = ANY(?)",
            (ids,),
        )
        return {int(r["id"]): dict(r) for r in await cur.fetchall()}

    async def plugin_bindings(self, ids: list[int]) -> dict[int, dict[str, Any]]:
        """What each plugin's seal is bound to (`engine/plugins/settings.py::binding`), by id."""
        cur = await self.conn.execute(
            "SELECT id, organization_id, ref FROM plugin WHERE id = ANY(?)", (ids,)
        )
        return {int(r["id"]): dict(r) for r in await cur.fetchall()}

    async def meta_sealed(self, keys: list[str]) -> dict[str, str]:
        """The `meta` documents among ``keys`` that hold a sealed value."""
        cur = await self.conn.execute(
            "SELECT key, value FROM meta WHERE key = ANY(?) AND value LIKE 'nc1:%'", (keys,)
        )
        return {str(r["key"]): str(r["value"]) for r in await cur.fetchall()}

    async def meta_reseal(self, key: str, old: str, new: str) -> bool:
        cur = await self.conn.execute(
            "UPDATE meta SET value = ? WHERE key = ? AND value = ? RETURNING key", (new, key, old)
        )
        return await cur.fetchone() is not None

    async def password_hashes(self) -> list[str]:
        """Every account's stored password hash — for counting the keys they were made with."""
        cur = await self.conn.execute(
            "SELECT password_hash FROM app_user WHERE password_hash IS NOT NULL ORDER BY id"
        )
        return [str(r[0]) for r in await cur.fetchall()]

    async def recovery_codes_before(self, epoch: float) -> int:
        """How many accounts hold an unused recovery code made before ``epoch``."""
        cur = await self.conn.execute(
            "SELECT count(DISTINCT user_id) FROM user_recovery_code WHERE used_at IS NULL "
            "AND created_at < to_timestamp(?)",
            (epoch,),
        )
        row = await cur.fetchone()
        return int(row[0]) if row else 0

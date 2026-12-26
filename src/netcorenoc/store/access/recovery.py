"""Recovery by email: a person's address and the single-use reset links (v0.30.0, ADR #445).

Storage only. What a valid address is, how long a link lives and who may ask for one are decided by
the routes (`api/access/recovery.py`); this module keeps the rows and the one rule only SQL can
keep cheaply — a link is consumed by the same statement that checks it, so it cannot be used twice.
"""

from __future__ import annotations

import os
from typing import Any

from netcorenoc.crosscutting.sealing import vault
from netcorenoc.store.core.base import StoreBase
from netcorenoc.store.core.sealing import (
    EMAIL,
    email_index,
    email_indexes,
    open_person,
    open_text,
    seal_text,
)

#: Expired links are kept this long (for an audit question asked the same day), then deleted.
RESET_GRACE_S = 86_400.0
#: The most accounts one address may reach; a shared mailbox is real, an unbounded fan-out is not.
MAX_ACCOUNTS_PER_EMAIL = 5


class RecoveryMixin(StoreBase):
    async def community_hmac_key(self) -> bytes:
        """The per-install 32-byte key communities are hashed under (F4), made once in `meta`.

        Read by the receiver at start and by the SNMP settings route, which hashes the communities
        an admin accepts under the same key, so the two always agree. The caller commits.
        """
        place = "meta:community_hmac_key"  # sealed at rest (ADR #453)
        cur = await self.conn.execute("SELECT value FROM meta WHERE key='community_hmac_key'")
        row = await cur.fetchone()
        if row is not None:
            return bytes.fromhex(str(open_text(place, row[0])))
        key = os.urandom(32)
        await self.conn.execute(
            "INSERT INTO meta (key, value) VALUES ('community_hmac_key', ?)",
            (vault.current().seal(place, key.hex()),),
        )
        return key

    async def set_user_email(self, user_id: int, email: str | None, now: float) -> None:
        """Sealed, with a keyed digest for the reset request's lookup (ADR #453). A link already
        sent went to the old address, so it is withdrawn with it."""
        await self.conn.execute(
            "UPDATE app_user SET email=?, email_index=?, updated_at=? WHERE id=?",
            (seal_text(EMAIL, email), email_index(email), now, user_id),
        )
        await self.withdraw_resets(user_id)

    async def withdraw_resets(self, user_id: int) -> int:
        """Every unused reset link of ``user_id`` stops working. Returns how many there were."""
        cur = await self.conn.execute(
            "DELETE FROM password_reset WHERE user_id=? AND used_at IS NULL RETURNING user_id",
            (user_id,),
        )
        return len(await cur.fetchall())

    async def replace_password(self, user_id: int, password_hash: str, now: float) -> None:
        """An administrator's reset: a new password the person must change at their next sign-in,
        and no reset link left that could race it. The caller revokes the sessions."""
        await self.conn.execute(
            "UPDATE app_user SET password_hash=?, must_change_password=true, updated_at=? "
            "WHERE id=?",
            (password_hash, now, user_id),
        )
        await self.withdraw_resets(user_id)

    async def recovery_accounts(self, login: str) -> list[dict[str, Any]]:
        """The enabled accounts a reset request names: by username, else by address."""
        cur = await self.conn.execute(
            "SELECT id, username, email FROM app_user WHERE NOT disabled AND email IS NOT NULL "
            "AND NOT EXISTS (SELECT 1 FROM sso_identity i WHERE i.user_id = app_user.id) "
            "AND (username=? OR (email_index = ANY(?) AND NOT EXISTS "
            "(SELECT 1 FROM app_user WHERE username=?))) ORDER BY id LIMIT ?",
            (login, email_indexes(login), login, MAX_ACCOUNTS_PER_EMAIL),
        )
        return [open_person(dict(r)) for r in await cur.fetchall()]

    async def reset_requested_since(self, user_id: int, since: float) -> bool:
        cur = await self.conn.execute(
            "SELECT 1 FROM password_reset WHERE user_id=? AND created_at>=? LIMIT 1",
            (user_id, since),
        )
        return await cur.fetchone() is not None

    async def create_reset(
        self, user_id: int, token_hash: str, now: float, expires_at: float, source_ip: str
    ) -> None:
        """A new link for `user_id`, superseding any it still had, and the table kept small."""
        await self.conn.execute(
            "DELETE FROM password_reset WHERE (user_id=? AND used_at IS NULL) OR expires_at<?",
            (user_id, now - RESET_GRACE_S),
        )
        await self.conn.execute(
            "INSERT INTO password_reset (user_id, token_hash, created_at, expires_at, source_ip) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, token_hash, now, expires_at, source_ip),
        )

    async def take_reset(self, token_hash: str, now: float) -> dict[str, Any] | None:
        """Consume a live link and return its account, or None. One statement: never twice."""
        cur = await self.conn.execute(
            "UPDATE password_reset SET used_at=? WHERE token_hash=? AND used_at IS NULL "
            "AND expires_at>? RETURNING user_id",
            (now, token_hash, now),
        )
        row = await cur.fetchone()
        if row is None:
            return None
        cur = await self.conn.execute(
            "SELECT id, username, disabled FROM app_user WHERE id=?", (int(row["user_id"]),)
        )
        user = await cur.fetchone()
        return dict(user) if user is not None and not user["disabled"] else None

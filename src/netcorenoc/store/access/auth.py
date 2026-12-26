"""Identity storage: users, sessions, and service tokens.

Storage only. The crypto — scrypt parameters, constant-time comparison, token minting — lives in
``netcorenoc.auth``, and nothing here decides whether a principal is authorized.
"""

from __future__ import annotations

from typing import Any

from netcorenoc.store.core.base import StoreBase
from netcorenoc.store.core.sealing import open_person


class AuthMixin(StoreBase):
    async def count_users(self) -> int:
        cur = await self.conn.execute("SELECT COUNT(*) FROM app_user")
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def count_enabled_admins(self, *, excluding: int | None = None) -> int:
        """Enabled admin accounts, optionally not counting one row (F79).

        `excluding` is what makes this answer a question about a *proposed* state rather than the
        current one: "how many enabled admins would remain if this user stopped being one" is the
        same query with its own row taken out, so a role change, a deletion and a disable all ask
        it the same way instead of each computing the remainder differently.
        """
        sql = "SELECT COUNT(*) FROM app_user WHERE role='admin' AND NOT disabled"
        params: tuple[int, ...] = ()
        if excluding is not None:
            sql += " AND id<>?"
            params = (excluding,)
        cur = await self.conn.execute(sql, params)
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def create_user(
        self, username: str, password_hash: str, role: str, must_change_password: bool, now: float
    ) -> int:
        cur = await self.conn.execute(
            "INSERT INTO app_user (username, password_hash, role, must_change_password, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?) RETURNING id",
            (username, password_hash, role, int(must_change_password), now, now),
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def make_owner_if_none(self, user_id: int) -> bool:
        """This admin becomes the super admin when the appliance has none (ADR #508)."""
        cur = await self.conn.execute(
            "UPDATE app_user SET is_owner=true WHERE id=? AND role='admin' AND NOT disabled "
            "AND NOT EXISTS (SELECT 1 FROM app_user o WHERE o.is_owner) RETURNING id",
            (user_id,),
        )
        return await cur.fetchone() is not None

    async def get_user_by_name(self, username: str) -> dict[str, Any] | None:
        cur = await self.conn.execute("SELECT * FROM app_user WHERE username=?", (username,))
        row = await cur.fetchone()
        return open_person(dict(row)) if row else None

    async def get_user(self, user_id: int) -> dict[str, Any] | None:
        cur = await self.conn.execute("SELECT * FROM app_user WHERE id=?", (user_id,))
        row = await cur.fetchone()
        return open_person(dict(row)) if row else None

    async def list_users(self) -> list[dict[str, Any]]:
        # v0.25.0: the display name and the photo's DIGEST, never the image (ADR #401, #402).
        cur = await self.conn.execute(
            "SELECT u.id, u.username, u.display_name, u.email, u.role, u.must_change_password, "
            "u.disabled, u.is_owner, u.created_at, a.sha256 AS avatar FROM app_user u "
            "LEFT JOIN user_avatar a ON a.user_id=u.id ORDER BY u.username"
        )
        return [open_person(dict(r)) for r in await cur.fetchall()]

    async def rehash_password(self, user_id: int, password_hash: str) -> None:
        """The same password under the current scheme (a successful sign-in upgrades it)."""
        await self.conn.execute(
            "UPDATE app_user SET password_hash=? WHERE id=?", (password_hash, user_id)
        )

    async def update_user_password(self, user_id: int, password_hash: str, now: float) -> None:
        await self.conn.execute(
            "UPDATE app_user SET password_hash=?, must_change_password=false, updated_at=? "
            "WHERE id=?",
            (password_hash, now, user_id),
        )

    async def set_user_role(self, user_id: int, role: str, now: float) -> None:
        await self.conn.execute(
            "UPDATE app_user SET role=?, updated_at=? WHERE id=?", (role, now, user_id)
        )

    async def set_must_change_password(self, user_id: int, flag: bool, now: float) -> None:
        await self.conn.execute(
            "UPDATE app_user SET must_change_password=?, updated_at=? WHERE id=?",
            (int(flag), now, user_id),
        )

    async def delete_user(self, user_id: int) -> bool:
        cur = await self.conn.execute("DELETE FROM app_user WHERE id=? RETURNING id", (user_id,))
        return await cur.fetchone() is not None

    async def create_session(
        self,
        session_hash: str,
        user_id: int,
        created_at: float,
        last_seen_at: float,
        idle_expiry: float,
        absolute_expiry: float,
        source_ip: str | None,
        sso_sid: str | None = None,
    ) -> None:
        await self.conn.execute(
            "INSERT INTO session (session_hash, user_id, created_at, last_seen_at, idle_expiry, "
            "absolute_expiry, source_ip, sso_sid) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                session_hash,
                user_id,
                created_at,
                last_seen_at,
                idle_expiry,
                absolute_expiry,
                source_ip,
                sso_sid,
            ),
        )

    async def get_session(self, session_hash: str) -> dict[str, Any] | None:
        cur = await self.conn.execute(
            "SELECT s.session_hash, s.user_id, s.created_at, s.idle_expiry, s.absolute_expiry, "
            "u.username, u.role, u.must_change_password, u.disabled, u.is_owner "
            "FROM session s JOIN app_user u ON u.id=s.user_id WHERE s.session_hash=?",
            (session_hash,),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def touch_session(
        self, session_hash: str, last_seen_at: float, idle_expiry: float
    ) -> None:
        await self.conn.execute(
            "UPDATE session SET last_seen_at=?, idle_expiry=? WHERE session_hash=?",
            (last_seen_at, idle_expiry, session_hash),
        )

    async def delete_session(self, session_hash: str) -> None:
        await self.conn.execute("DELETE FROM session WHERE session_hash=?", (session_hash,))

    async def revoke_user_sessions(self, user_id: int) -> int:
        cur = await self.conn.execute(
            "DELETE FROM session WHERE user_id=? RETURNING session_hash", (user_id,)
        )
        return len(list(await cur.fetchall()))

    async def purge_expired_sessions(self, now: float) -> int:
        cur = await self.conn.execute(
            "DELETE FROM session WHERE absolute_expiry < ? OR idle_expiry < ? "
            "RETURNING session_hash",
            (now, now),
        )
        return len(list(await cur.fetchall()))

    async def create_token(
        self, token_hash: str, name: str, role: str, created_by: str | None, now: float
    ) -> int:
        cur = await self.conn.execute(
            "INSERT INTO api_token (token_hash, name, role, created_at, created_by) "
            "VALUES (?, ?, ?, ?, ?) RETURNING id",
            (token_hash, name, role, now, created_by),
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def get_token(self, token_hash: str) -> dict[str, Any] | None:
        # ADR #465: a paused NOC agent's key opens nothing until a person resumes it — pausing
        # is a kill switch, and one that left the agent free to act would not be one.
        cur = await self.conn.execute(
            "SELECT id, token_hash, name, role, revoked, last_used_at FROM api_token "
            "WHERE token_hash=? AND NOT EXISTS (SELECT 1 FROM noc_agent g "
            "WHERE g.token_id = api_token.id AND g.status = 'paused')",
            (token_hash,),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def list_tokens(self) -> list[dict[str, Any]]:
        cur = await self.conn.execute(
            "SELECT id, name, role, purpose, created_at, created_by, last_used_at, revoked "
            "FROM api_token ORDER BY revoked, name"
        )
        return [dict(r) for r in await cur.fetchall()]

    async def touch_token_used(self, token_hash: str, now: float) -> None:
        await self.conn.execute(
            "UPDATE api_token SET last_used_at=? WHERE token_hash=?", (now, token_hash)
        )

    async def revoke_token(self, token_id: int, now: float) -> dict[str, Any] | None:
        cur = await self.conn.execute(
            "UPDATE api_token SET revoked=true, revoked_at=? WHERE id=? AND NOT revoked "
            "RETURNING name",
            (now, token_id),
        )
        row = await cur.fetchone()
        return {"name": str(row[0])} if row else None

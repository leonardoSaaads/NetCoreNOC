"""Who signs in through the identity provider, and the sign-ins under way (ADRs #570-#574).

Storage only. Who may come in, with what role and reach, is decided by `crosscutting/sso/`
and applied by `api/access/sso_people.py`; this module keeps the rows, and the rules a statement
keeps best: a flow is taken once, and a confirmation is spent by the statement that checks it.
"""

from __future__ import annotations

import json
from typing import Any

from netcorenoc.crosscutting.identity import auth
from netcorenoc.crosscutting.sealing import vault
from netcorenoc.crosscutting.sso.config import (
    META_KEY,
    SsoConfig,
    from_document,
    to_document,
)
from netcorenoc.store.core.base import StoreBase
from netcorenoc.store.core.sealing import email_indexes, open_person

DRAFT_PLACE = "sso_flow.draft"
#: A finished flow is kept this long past its expiry: a tested configuration may still be saved.
FLOW_GRACE_S = 3600.0
#: How long a confirmation is good for once the provider has answered: the page is waiting for it.
CONFIRMED_FOR_S = 120.0

_PERSON = (
    "SELECT u.id, u.username, u.display_name, u.email, u.role, u.disabled, u.is_owner, "
    "i.subject, i.external_id, i.origin, i.active, i.claimed_groups, i.created_at, i.updated_at, "
    "i.last_sign_in_at FROM sso_identity i JOIN app_user u ON u.id = i.user_id "
)


class SsoMixin(StoreBase):
    async def sso_config(self) -> SsoConfig:
        return from_document(await self.get_meta(META_KEY))  # type: ignore[attr-defined]

    async def set_sso_config(self, config: SsoConfig) -> None:
        await self.set_meta(META_KEY, to_document(config))  # type: ignore[attr-defined]

    # -- the people -------------------------------------------------------------------------------

    async def sso_person(self, user_id: int) -> dict[str, Any] | None:
        """An account that signs in through the provider; None for one with a password, or none."""
        cur = await self.conn.execute(_PERSON + "WHERE i.user_id=?", (user_id,))
        row = await cur.fetchone()
        return open_person(dict(row)) if row else None

    async def sso_people(self, user_ids: list[int] | None = None) -> list[dict[str, Any]]:
        """Those accounts, by id; every one, or the ones asked for."""
        cur = await self.conn.execute(
            _PERSON + "WHERE (?::integer[] IS NULL OR i.user_id = ANY(?)) ORDER BY i.user_id",
            (user_ids, user_ids),
        )
        return [open_person(dict(r)) for r in await cur.fetchall()]

    async def sso_page(
        self,
        *,
        user_id: int | None,
        username: str | None,
        external_id: str | None,
        email: str | None,
        skip: int,
        take: int,
    ) -> tuple[int, list[dict[str, Any]]]:
        """How many of those accounts match, and one page of them in a fixed order."""
        digests = email_indexes(email) if email is not None else None
        cur = await self.conn.execute(
            _PERSON.replace("SELECT ", "SELECT count(*) OVER () AS total, ", 1)
            + "WHERE (?::integer IS NULL OR i.user_id=?) "
            "AND (?::text IS NULL OR lower(u.username)=lower(?)) "
            "AND (?::text IS NULL OR i.external_id=?) "
            "AND (?::text[] IS NULL OR u.email_index = ANY(?)) "
            "ORDER BY i.user_id OFFSET ? LIMIT ?",
            (
                user_id,
                user_id,
                username,
                username,
                external_id,
                external_id,
                digests,
                digests,
                skip,
                take,
            ),
        )
        rows = [open_person(dict(r)) for r in await cur.fetchall()]
        return (int(rows[0]["total"]) if rows else 0), rows

    async def sso_match(self, subject: str, username: str) -> dict[str, Any] | None:
        """The account a sign-in belongs to: the one already tied to this subject; else one waiting
        for its first sign-in, provisioned with this identifier or under this name."""
        cur = await self.conn.execute(
            _PERSON + "WHERE i.subject=? OR (i.subject IS NULL AND (i.external_id=? OR "
            "lower(u.username)=lower(?))) "
            "ORDER BY i.subject IS NULL, i.external_id IS DISTINCT FROM ?, i.user_id LIMIT 1",
            (subject, subject, username, subject),
        )
        row = await cur.fetchone()
        return open_person(dict(row)) if row else None

    async def username_holders(self, username: str) -> list[int]:
        """The accounts with this name in any case: the provider's names do not differ by case."""
        cur = await self.conn.execute(
            "SELECT id FROM app_user WHERE lower(username)=lower(?) ORDER BY id", (username,)
        )
        return [int(r["id"]) for r in await cur.fetchall()]

    async def create_sso_user(
        self, username: str, origin: str, now: float, *, external_id: str | None = None
    ) -> int:
        """An account with no password and, until its groups say otherwise, no access: a disabled
        viewer. The caller gives it what its groups give (`sso_people.settle`)."""
        uid = await self.create_user(username, auth.NO_PASSWORD, "viewer", False, now)  # type: ignore[attr-defined]
        await self.conn.execute("UPDATE app_user SET disabled=true WHERE id=?", (uid,))
        await self.tie_to_provider(uid, origin, now, external_id=external_id)
        return int(uid)

    async def tie_to_provider(
        self, user_id: int, origin: str, now: float, *, external_id: str | None = None
    ) -> None:
        """This account signs in through the provider from now on: whatever let it in before — a
        password, an authenticator, a reset link, a sign-in half-way — goes with this statement."""
        await self.conn.execute(
            "INSERT INTO sso_identity (user_id, external_id, origin, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, external_id, origin, now, now),
        )
        await self.conn.execute(
            "UPDATE app_user SET password_hash=?, must_change_password=false, updated_at=? "
            "WHERE id=?",
            (auth.NO_PASSWORD, now, user_id),
        )
        for table in ("login_challenge", "password_reset", "user_second_factor"):
            await self.conn.execute(
                f"DELETE FROM {table} WHERE user_id=?",  # nosec B608 - the three names above
                (user_id,),
            )

    async def untie_from_provider(self, user_id: int) -> bool:
        """The account is this appliance's again. The caller gives it a password to change."""
        cur = await self.conn.execute(
            "DELETE FROM sso_identity WHERE user_id=? RETURNING user_id", (user_id,)
        )
        return await cur.fetchone() is not None

    async def sso_signed_in(
        self, user_id: int, subject: str, groups: list[str], now: float
    ) -> None:
        await self.conn.execute(
            "UPDATE sso_identity SET subject=?, claimed_groups=?, last_sign_in_at=?, updated_at=? "
            "WHERE user_id=?",
            (subject, groups, now, now, user_id),
        )

    async def set_sso_attributes(
        self, user_id: int, *, active: bool, external_id: str | None, now: float
    ) -> None:
        await self.conn.execute(
            "UPDATE sso_identity SET active=?, external_id=?, updated_at=? WHERE user_id=?",
            (active, external_id, now, user_id),
        )

    async def rename_user(self, user_id: int, username: str, now: float) -> None:
        await self.conn.execute(
            "UPDATE app_user SET username=?, updated_at=? WHERE id=?", (username, now, user_id)
        )

    async def set_user_access(self, user_id: int, role: str, disabled: bool, now: float) -> None:
        await self.conn.execute(
            "UPDATE app_user SET role=?, disabled=?, updated_at=? WHERE id=?",
            (role, disabled, now, user_id),
        )

    async def forget_provider(self) -> None:
        """Another issuer: who each person was at the old one says nothing about the new one, whose
        first sign-in ties each account again. Sessions the old one opened end with it."""
        await self.conn.execute("UPDATE sso_identity SET subject=NULL, claimed_groups=NULL")
        await self.end_sso_sessions()

    # -- sessions ---------------------------------------------------------------------------------

    async def end_sso_sessions(self, *, sid: str | None = None, subject: str | None = None) -> int:
        """Sessions opened through the provider: one of its sessions (``sid``), every session of a
        person of its (``subject``), or — with neither — all of them."""
        cur = await self.conn.execute(
            "DELETE FROM session s USING sso_identity i WHERE i.user_id = s.user_id "
            "AND (?::text IS NULL OR s.sso_sid = ?) AND (?::text IS NULL OR i.subject = ?) "
            "RETURNING s.id",
            (sid, sid, subject, subject),
        )
        return len(await cur.fetchall())

    async def end_password_sign_ins(self) -> int:
        """Only the super admin may use a password from now on (ADR #574): every other session a
        password opened ends, and so does every sign-in half-way through."""
        others = (
            "(SELECT u.id FROM app_user u WHERE NOT u.is_owner AND NOT EXISTS "
            "(SELECT 1 FROM sso_identity i WHERE i.user_id = u.id))"
        )
        await self.conn.execute(
            f"DELETE FROM login_challenge WHERE user_id IN {others}"  # nosec B608 - a constant
        )
        cur = await self.conn.execute(
            f"DELETE FROM session WHERE user_id IN {others} RETURNING id"  # nosec B608 - a constant
        )
        return len(await cur.fetchall())

    async def emergency_access(self) -> dict[str, Any]:
        """The super admin's way in without the provider: who it is, whether it would work (a
        password they chose, an authenticator), and when it was last used."""
        cur = await self.conn.execute(
            "SELECT u.username, NOT u.must_change_password AND f.user_id IS NOT NULL AS ready "
            "FROM app_user u LEFT JOIN user_second_factor f ON f.user_id = u.id WHERE u.is_owner"
        )
        row = await cur.fetchone()
        cur = await self.conn.execute(
            "SELECT max(ts) AS used_at FROM audit_log WHERE action='login.emergency'"
        )
        used = await cur.fetchone()
        return {
            "username": row["username"] if row else None,
            "ready": bool(row["ready"]) if row else False,
            "used_at": used["used_at"] if used else None,
        }

    # -- a flow at the provider ------------------------------------------------------------------

    async def create_sso_flow(
        self,
        state_hash: str,
        browser_hash: str,
        purpose: str,
        now: float,
        expires_at: float,
        source_ip: str | None,
        *,
        user_id: int | None = None,
        session_hash: str | None = None,
        handle_hash: str | None = None,
        draft: SsoConfig | None = None,
    ) -> None:
        await self.conn.execute("DELETE FROM sso_flow WHERE expires_at<?", (now - FLOW_GRACE_S,))
        sealed = vault.current().seal(DRAFT_PLACE, to_document(draft)) if draft else None
        await self.conn.execute(
            "INSERT INTO sso_flow (state_hash, browser_hash, purpose, user_id, session_hash, "
            "handle_hash, draft, created_at, expires_at, source_ip) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                state_hash,
                browser_hash,
                purpose,
                user_id,
                session_hash,
                handle_hash,
                sealed,
                now,
                expires_at,
                source_ip,
            ),
        )

    async def take_sso_flow(
        self, state_hash: str, browser_hash: str, now: float
    ) -> dict[str, Any] | None:
        """The flow a browser came back with — the browser that began it, once, and before it
        expired; else None."""
        cur = await self.conn.execute(
            "UPDATE sso_flow SET taken_at=? WHERE state_hash=? AND browser_hash=? "
            "AND taken_at IS NULL AND expires_at>=? "
            "RETURNING state_hash, purpose, user_id, draft, created_at",
            (now, state_hash, browser_hash, now),
        )
        row = await cur.fetchone()
        if row is None:
            return None
        out = dict(row)
        if out["draft"] is not None:
            out["draft"] = from_document(vault.current().open_text(DRAFT_PLACE, out["draft"]))
        return out

    async def end_sso_flow(self, state_hash: str, outcome: dict[str, Any], now: float) -> None:
        await self.conn.execute(
            "UPDATE sso_flow SET ended_at=?, outcome=? WHERE state_hash=?",
            (now, json.dumps(outcome), state_hash),
        )

    async def drop_sso_flow(self, state_hash: str) -> None:
        await self.conn.execute("DELETE FROM sso_flow WHERE state_hash=?", (state_hash,))

    async def sso_flow_outcome(
        self, handle_hash: str, user_id: int, session_hash: str, now: float
    ) -> dict[str, Any] | None:
        """How the flow a page waits for stands: None when there is none of this person's, in this
        session; else its purpose and ``outcome`` (None while the provider has not answered)."""
        cur = await self.conn.execute(
            "SELECT purpose, outcome, taken_at, expires_at FROM sso_flow "
            "WHERE handle_hash=? AND user_id=? AND session_hash=?",
            (handle_hash, user_id, session_hash),
        )
        row = await cur.fetchone()
        if row is None or (row["outcome"] is None and row["expires_at"] < now):
            return None
        outcome = json.loads(row["outcome"]) if row["outcome"] is not None else None
        return {"purpose": row["purpose"], "outcome": outcome}

    async def spend_sso_confirmation(
        self, handle_hash: str, user_id: int, session_hash: str, now: float
    ) -> dict[str, Any] | None:
        """The confirmation the provider gave this person, in this session, just now — once."""
        cur = await self.conn.execute(
            "DELETE FROM sso_flow WHERE handle_hash=? AND user_id=? AND session_hash=? "
            "AND purpose='step-up' AND ended_at>=? AND outcome->>'status'='ok' RETURNING outcome",
            (handle_hash, user_id, session_hash, now - CONFIRMED_FOR_S),
        )
        row = await cur.fetchone()
        return dict(json.loads(row["outcome"])) if row else None

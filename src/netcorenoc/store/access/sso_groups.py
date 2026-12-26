"""The groups the identity provider pushes over SCIM, and who is in them (ADR #572).

Storage only; a group's name is compared without case, as SCIM has it.
"""

from __future__ import annotations

from typing import Any

from netcorenoc.store.core.base import StoreBase


class SsoGroupMixin(StoreBase):
    async def sso_groups_pushed(self) -> set[str]:
        """The groups whose members the provider pushes, by name and by its own identifier: for
        them, what a sign-in's token says no longer counts."""
        cur = await self.conn.execute(
            "SELECT display_name, external_id FROM sso_group WHERE had_members"
        )
        rows = await cur.fetchall()
        return {str(v) for row in rows for v in (row["display_name"], row["external_id"]) if v}

    async def sso_groups_of(self, user_ids: list[int]) -> dict[int, list[str]]:
        """Each person's pushed groups, as a rule may name them: by name and by identifier."""
        out: dict[int, list[str]] = {uid: [] for uid in user_ids}
        for uid, groups in (await self.sso_groups_with(user_ids)).items():
            out[uid] = [v for _id, name, external in groups for v in (name, external) if v]
        return out

    async def list_sso_groups(self) -> list[dict[str, Any]]:
        """Every pushed group with how many are in it."""
        cur = await self.conn.execute(
            "SELECT g.id, g.display_name, g.external_id, "
            "count(m.user_id) AS members FROM sso_group g "
            "LEFT JOIN sso_group_member m ON m.group_id = g.id GROUP BY g.id ORDER BY g.id"
        )
        return [dict(r) for r in await cur.fetchall()]

    async def sso_group_page(
        self,
        *,
        group_id: int | None,
        name: str | None,
        external_id: str | None,
        skip: int,
        take: int,
    ) -> tuple[int, list[dict[str, Any]]]:
        """How many groups match, and one page of them in a fixed order."""
        cur = await self.conn.execute(
            "SELECT id, display_name, external_id, created_at, updated_at, "
            "count(*) OVER () AS total FROM sso_group "
            "WHERE (?::integer IS NULL OR id=?) AND (?::text IS NULL OR external_id=?) "
            "AND (?::text IS NULL OR lower(display_name)=lower(?)) ORDER BY id OFFSET ? LIMIT ?",
            (group_id, group_id, external_id, external_id, name, name, skip, take),
        )
        rows = [dict(r) for r in await cur.fetchall()]
        return (int(rows[0]["total"]) if rows else 0), rows

    async def sso_group(self, group_id: int) -> dict[str, Any] | None:
        cur = await self.conn.execute(
            "SELECT id, display_name, external_id, had_members, created_at, updated_at "
            "FROM sso_group WHERE id=?",
            (group_id,),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def sso_group_named(self, name: str) -> int | None:
        cur = await self.conn.execute(
            "SELECT id FROM sso_group WHERE lower(display_name)=lower(?)", (name,)
        )
        row = await cur.fetchone()
        return int(row["id"]) if row else None

    async def sso_group_members(self, group_ids: list[int]) -> dict[int, list[tuple[int, str]]]:
        """``(user id, username)`` of everyone in each group."""
        cur = await self.conn.execute(
            "SELECT m.group_id, u.id, u.username FROM sso_group_member m "
            "JOIN app_user u ON u.id = m.user_id WHERE m.group_id = ANY(?) "
            "ORDER BY m.group_id, u.id",
            (group_ids,),
        )
        out: dict[int, list[tuple[int, str]]] = {gid: [] for gid in group_ids}
        for row in await cur.fetchall():
            out[int(row["group_id"])].append((int(row["id"]), str(row["username"])))
        return out

    async def sso_groups_with(
        self, user_ids: list[int]
    ) -> dict[int, list[tuple[int, str, str | None]]]:
        """``(group id, name, the provider's identifier)`` of every group each person is in."""
        cur = await self.conn.execute(
            "SELECT m.user_id, g.id, g.display_name, g.external_id FROM sso_group_member m "
            "JOIN sso_group g ON g.id = m.group_id WHERE m.user_id = ANY(?) "
            "ORDER BY m.user_id, g.id",
            (user_ids,),
        )
        out: dict[int, list[tuple[int, str, str | None]]] = {uid: [] for uid in user_ids}
        for row in await cur.fetchall():
            group = (int(row["id"]), str(row["display_name"]), row["external_id"])
            out[int(row["user_id"])].append(group)
        return out

    async def create_sso_group(self, name: str, external_id: str | None, now: float) -> int:
        cur = await self.conn.execute(
            "INSERT INTO sso_group (display_name, external_id, created_at, updated_at) "
            "VALUES (?, ?, ?, ?) RETURNING id",
            (name, external_id, now, now),
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row["id"])

    async def set_sso_group(
        self, group_id: int, name: str, external_id: str | None, now: float
    ) -> None:
        await self.conn.execute(
            "UPDATE sso_group SET display_name=?, external_id=?, updated_at=? WHERE id=?",
            (name, external_id, now, group_id),
        )

    async def set_sso_group_members(self, group_id: int, user_ids: list[int]) -> None:
        """Exactly these are in the group. One that is no account of the provider's is left out:
        the caller says how many (a stale member must not stop the others from being removed)."""
        await self.conn.execute(
            "DELETE FROM sso_group_member WHERE group_id=? AND NOT user_id = ANY(?)",
            (group_id, user_ids),
        )
        await self.conn.execute(
            "INSERT INTO sso_group_member (group_id, user_id) SELECT ?, i.user_id "
            "FROM sso_identity i WHERE i.user_id = ANY(?) ON CONFLICT DO NOTHING",
            (group_id, user_ids),
        )
        await self.conn.execute(
            "UPDATE sso_group SET had_members=true WHERE id=? AND NOT had_members AND EXISTS "
            "(SELECT 1 FROM sso_group_member m WHERE m.group_id = sso_group.id)",
            (group_id,),
        )

    async def forget_claims(self, group_id: int, names: list[str]) -> bool:
        """What sign-ins said about a group under these names, forgotten once the provider pushes
        its members: a claim left behind would give the access back the day the pushed group goes.
        True when there was one."""
        cur = await self.conn.execute(
            "UPDATE sso_identity SET claimed_groups = ARRAY(SELECT g FROM unnest(claimed_groups) "
            "WITH ORDINALITY AS c(g, at) WHERE NOT g = ANY(?) ORDER BY at) "
            "WHERE claimed_groups && ? AND EXISTS "
            "(SELECT 1 FROM sso_group WHERE id=? AND had_members) RETURNING user_id",
            (names, names, group_id),
        )
        return bool(await cur.fetchall())

    async def delete_sso_group(self, group_id: int) -> bool:
        cur = await self.conn.execute("DELETE FROM sso_group WHERE id=? RETURNING id", (group_id,))
        return await cur.fetchone() is not None

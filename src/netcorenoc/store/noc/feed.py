"""A case's feed: append-only posts and the people a `specified` post names (ADR #461).

Storage only. Who may read a post is `engine/noc/feed.py`, decided per reader over what this
returns; the table refuses an edit or a delete (`migrations/0034_noc_cases.sql`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from netcorenoc.store.core import rows
from netcorenoc.store.core.base import StoreBase

#: The bell shows a mention this long (ADR #589); its case keeps it for good.
NOTIFICATION_KEPT_S = 14 * 24 * 3600.0


class NocFeedMixin(StoreBase):
    async def noc_post(
        self,
        situation_id: int,
        author: Mapping[str, Any],
        *,
        visibility: str,
        kind: str,
        body: str,
        readers: Sequence[int] = (),
        now: float,
    ) -> int:
        """One post. ``author`` carries ref, name, kind and role (role ``None`` for the system)."""
        with rows.appliance():  # a merge or a move writes in a case that has nobody left in it
            cur = await self.conn.execute(
                "INSERT INTO noc_case_post (situation_id, author_ref, author_name, author_kind, "
                "author_role, visibility, kind, body, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
                (
                    situation_id,
                    author["ref"],
                    author["name"],
                    author["kind"],
                    author.get("role"),
                    visibility,
                    kind,
                    body,
                    now,
                ),
            )
        row = await cur.fetchone()
        assert row is not None
        post_id = int(row[0])
        for user_id in sorted(set(readers)):
            await self.conn.execute(
                "INSERT INTO noc_case_post_reader (post_id, user_id) VALUES (?, ?)",
                (post_id, user_id),
            )
        return post_id

    async def noc_posts(
        self, situation_id: int, *, limit: int = 100, before: int | None = None
    ) -> list[dict[str, Any]]:
        """Newest first, each with the user ids it names (empty unless `specified`)."""
        cur = await self.conn.execute(
            "SELECT p.id, p.author_ref, p.author_name, p.author_kind, p.author_role, "
            "p.visibility, p.kind, p.body, p.created_at, "
            "COALESCE(array_agg(r.user_id ORDER BY r.user_id) "
            "FILTER (WHERE r.user_id IS NOT NULL), '{}') AS readers FROM noc_case_post p "
            "LEFT JOIN noc_case_post_reader r ON r.post_id = p.id "
            "WHERE p.situation_id = ? AND (?::bigint IS NULL OR p.id < ?) "
            "GROUP BY p.id ORDER BY p.id DESC LIMIT ?",
            (situation_id, before, before, limit),
        )
        return [{**dict(r), "readers": list(r["readers"])} for r in await cur.fetchall()]

    async def noc_newest_post(self, situation_id: int, *, internal: bool) -> int:
        """The newest post's id — of those a reader outside the NOC may be shown, when not
        ``internal``: a page that has it open reads the feed again when it moves (ADR #596)."""
        cur = await self.conn.execute(
            "SELECT id FROM noc_case_post WHERE situation_id = ? AND (? OR visibility <> "
            "'internal') ORDER BY id DESC LIMIT 1",
            (situation_id, internal),
        )
        row = await cur.fetchone()
        return int(row[0]) if row else 0

    async def noc_people(self) -> list[dict[str, Any]]:
        """Every enabled account a `specified` post may name: id and username only."""
        cur = await self.conn.execute(
            "SELECT id, username, role FROM app_user WHERE NOT disabled ORDER BY username"
        )
        return [dict(r) for r in await cur.fetchall()]

    # -- mentions (ADR #518) -----------------------------------------------------------------

    async def noc_notify(
        self,
        user_id: int,
        *,
        situation_id: int,
        post_id: int,
        actor: str,
        text: str,
        now: float,
    ) -> int:
        """A person was mentioned on a case's feed: one notification, unread."""
        cur = await self.conn.execute(
            "INSERT INTO noc_notification (user_id, kind, situation_id, post_id, actor, text, "
            "created_at) VALUES (?, 'mention', ?, ?, ?, ?, ?) RETURNING id",
            (user_id, situation_id, post_id, actor[:200], text[:400], now),
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def noc_notifications(
        self, user_id: int, now: float, limit: int = 30
    ) -> list[dict[str, Any]]:
        """What still asks for a person, newest first: unread, on a case not closed, no older than
        ``NOTIFICATION_KEPT_S`` — each with its post's visibility, author and readers, so the route
        shows only what the person may still read."""
        cur = await self.conn.execute(
            "SELECT n.id, n.kind, n.situation_id, n.post_id, n.actor, n.text, n.created_at, "
            "p.visibility, p.author_ref, "
            "COALESCE((SELECT array_agg(r.user_id) FROM noc_case_post_reader r "
            "WHERE r.post_id = n.post_id), '{}') AS readers "
            "FROM noc_notification n JOIN noc_case c ON c.situation_id = n.situation_id "
            "LEFT JOIN noc_case_post p ON p.id = n.post_id "
            "WHERE n.user_id = ? AND n.read_at IS NULL AND n.created_at > ? "
            "AND c.status <> 'closed' ORDER BY n.id DESC LIMIT ?",
            (user_id, now - NOTIFICATION_KEPT_S, limit),
        )
        return [{**dict(r), "readers": list(r["readers"])} for r in await cur.fetchall()]

    async def noc_notifications_read(self, user_id: int, ids: list[int] | None, now: float) -> int:
        """Mark a person's notifications read — these ``ids``, or every one. How many changed."""
        if ids is None:
            cur = await self.conn.execute(
                "UPDATE noc_notification SET read_at = ? WHERE user_id = ? AND read_at IS NULL "
                "RETURNING id",
                (now, user_id),
            )
        else:
            cur = await self.conn.execute(
                "UPDATE noc_notification SET read_at = ? WHERE user_id = ? AND read_at IS NULL "
                "AND id = ANY(?::bigint[]) RETURNING id",
                (now, user_id, ids),
            )
        return len(await cur.fetchall())

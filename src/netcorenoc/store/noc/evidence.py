"""What a routine puts in a case beside its words: files and readings (ADRs #594, #595).

Storage only, and append-only as the post each belongs to. **Whoever may read the post may read
them**: every query here answers the post's visibility, author and readers, and the route asks
`engine/noc/feed.py` as it does for the post itself.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol

from netcorenoc.store.core.base import StoreBase

#: Who may read a file or a reading: its post's columns, as `noc_posts` answers them.
_SEEN_BY = (
    "p.visibility, p.author_ref, COALESCE((SELECT array_agg(r.user_id) FROM noc_case_post_reader r "
    "WHERE r.post_id = p.id), '{}') AS readers"
)


class KeptFile(Protocol):
    """What is kept of a file: `engine/noc/casefiles.py` decides what may be one."""

    @property
    def kind(self) -> str: ...
    @property
    def name(self) -> str: ...
    @property
    def mime(self) -> str: ...
    @property
    def data(self) -> bytes: ...
    @property
    def sha256(self) -> str: ...
    @property
    def about_json(self) -> str: ...


class KeptReading(Protocol):
    """What is kept of a number: `engine/noc/readings.py` says what it means."""

    @property
    def host(self) -> str: ...
    @property
    def name(self) -> str: ...
    @property
    def label(self) -> str: ...
    @property
    def value(self) -> float | None: ...
    @property
    def unit(self) -> str: ...
    @property
    def low(self) -> float | None: ...
    @property
    def high(self) -> float | None: ...


class NocEvidenceMixin(StoreBase):
    async def noc_case_file_count(self, situation_id: int) -> int:
        cur = await self.conn.execute(
            "SELECT count(*) FROM noc_case_file WHERE situation_id = ?", (situation_id,)
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def noc_add_case_file(
        self, situation_id: int, post_id: int, found: KeptFile, now: float
    ) -> int:
        cur = await self.conn.execute(
            "INSERT INTO noc_case_file (situation_id, post_id, kind, name, mime, size, sha256, "
            "content, about, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
            (
                situation_id,
                post_id,
                found.kind,
                found.name,
                found.mime,
                len(found.data),
                found.sha256,
                found.data,
                found.about_json,
                now,
            ),
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def noc_case_files(self, posts: Sequence[int]) -> dict[int, list[dict[str, Any]]]:
        """The files of ``posts``, by post, without their bytes."""
        if not posts:
            return {}
        cur = await self.conn.execute(
            "SELECT id, post_id, kind, name, size, about FROM noc_case_file "
            "WHERE post_id = ANY(?::bigint[]) ORDER BY id",
            (list(posts),),
        )
        out: dict[int, list[dict[str, Any]]] = {}
        for row in await cur.fetchall():
            out.setdefault(int(row["post_id"]), []).append(dict(row))
        return out

    async def noc_post_readings(self, posts: Sequence[int]) -> dict[int, list[dict[str, Any]]]:
        """The readings taken with ``posts``, by post."""
        if not posts:
            return {}
        cur = await self.conn.execute(
            "SELECT post_id, host, name, label, value, unit, low, high, taken_at "
            "FROM noc_case_reading WHERE post_id = ANY(?::bigint[]) ORDER BY id",
            (list(posts),),
        )
        out: dict[int, list[dict[str, Any]]] = {}
        for row in await cur.fetchall():
            out.setdefault(int(row["post_id"]), []).append(dict(row))
        return out

    async def noc_case_file(self, situation_id: int, file_id: int) -> dict[str, Any] | None:
        """One file of that case with its bytes, and who may read it."""
        cur = await self.conn.execute(
            f"SELECT f.id, f.kind, f.name, f.mime, f.sha256, f.content, {_SEEN_BY} "  # nosec B608
            "FROM noc_case_file f JOIN noc_case_post p ON p.id = f.post_id "
            "WHERE f.situation_id = ? AND f.id = ?",
            (situation_id, file_id),
        )
        row = await cur.fetchone()
        return {**dict(row), "readers": list(row["readers"])} if row else None

    async def noc_add_readings(
        self, situation_id: int, post_id: int, readings: Sequence[KeptReading], now: float
    ) -> None:
        for r in readings:
            await self.conn.execute(
                "INSERT INTO noc_case_reading (situation_id, post_id, host, name, label, value, "
                "unit, low, high, taken_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    situation_id,
                    post_id,
                    r.host,
                    r.name,
                    r.label,
                    r.value,
                    r.unit,
                    r.low,
                    r.high,
                    now,
                ),
            )

    async def noc_readings(self, situation_id: int, limit: int = 600) -> list[dict[str, Any]]:
        """A case's readings, newest first, each with who may read it and what its element is
        called."""
        cur = await self.conn.execute(
            "SELECT m.id, m.post_id, m.host, m.name, m.label, m.value, m.unit, m.low, m.high, "
            f"m.taken_at, {_SEEN_BY}, (SELECT l.label FROM situation s JOIN ne n "  # nosec B608
            "ON n.broker_id = s.broker_id AND host(n.ip) = m.host "
            + self._label_join("l", "ne", "n.id")
            + "WHERE s.id = m.situation_id LIMIT 1) AS element FROM noc_case_reading m "
            "JOIN noc_case_post p ON p.id = m.post_id WHERE m.situation_id = ? "
            "ORDER BY m.id DESC LIMIT ?",
            (situation_id, limit),
        )
        return [{**dict(r), "readers": list(r["readers"])} for r in await cur.fetchall()]

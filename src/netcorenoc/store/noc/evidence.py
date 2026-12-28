"""What stands in a case beside its words: files and readings (ADRs #594, #595, #602).

Storage only, and append-only as the post each belongs to; a file's bytes may be taken out,
once. **Whoever may read the post may read them**: every query here answers the post's visibility,
author and readers, and the route asks `engine/noc/feed.py` as it does for the post itself.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol

from netcorenoc.store.core import rows
from netcorenoc.store.core.base import StoreBase
from netcorenoc.store.noc.whose import WHOSE

#: Who may read a file or a reading: its post's columns, as `noc_posts` answers them.
_SEEN_BY = (
    "p.visibility, p.author_ref, COALESCE((SELECT array_agg(r.user_id) FROM noc_case_post_reader r "
    "WHERE r.post_id = p.id), '{}') AS readers"
)


#: A file as a list shows it, and the customer whose device it came from: in a case with equipment
#: of two, the route shows each its own.
_LISTED = (
    "f.id, f.post_id, f.kind, f.name, f.size, f.about, f.host, f.created_at, f.removed_at, "
    "f.removed_by, (SELECT COALESCE(fn.organization_id, fb.organization_id) FROM situation fs "
    "JOIN ne fn ON fn.broker_id = fs.broker_id AND host(fn.ip) = f.host "
    "JOIN broker fb ON fb.id = fn.broker_id WHERE fs.id = f.situation_id LIMIT 1) AS customer"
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
    @property
    def host(self) -> str: ...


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
    async def noc_case_file_usage(self, situation_id: int) -> tuple[int, int]:
        """How many files a case has, and their bytes; one taken out no longer counts."""
        cur = await self.conn.execute(
            "SELECT count(*), COALESCE(sum(size), 0)::bigint FROM noc_case_file "
            "WHERE situation_id = ? AND removed_at IS NULL",
            (situation_id,),
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row[0]), int(row[1])

    async def noc_add_case_file(
        self, situation_id: int, post_id: int, found: KeptFile, now: float
    ) -> int:
        with rows.appliance():  # with its post (`noc_post`)
            cur = await self.conn.execute(
                "INSERT INTO noc_case_file (situation_id, post_id, kind, name, mime, size, sha256, "
                "content, about, host, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "RETURNING id",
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
                    found.host,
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
            f"SELECT {_LISTED} FROM noc_case_file f "  # nosec B608
            "WHERE f.post_id = ANY(?::bigint[]) ORDER BY f.id",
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

    async def noc_files_of(self, situation_id: int) -> list[dict[str, Any]]:
        """A case's files, newest first, without their bytes, each with who may read it."""
        cur = await self.conn.execute(
            f"SELECT {_LISTED}, p.author_name AS author, {_SEEN_BY} "  # nosec B608
            "FROM noc_case_file f JOIN noc_case_post p ON p.id = f.post_id "
            "WHERE f.situation_id = ? ORDER BY f.id DESC",
            (situation_id,),
        )
        return [{**dict(r), "readers": list(r["readers"])} for r in await cur.fetchall()]

    async def noc_case_file(self, situation_id: int, file_id: int) -> dict[str, Any] | None:
        """One file of that case with its bytes, and who may read it."""
        cur = await self.conn.execute(
            f"SELECT {_LISTED}, f.mime, f.sha256, f.content, {_SEEN_BY} "  # nosec B608
            "FROM noc_case_file f JOIN noc_case_post p ON p.id = f.post_id "
            "WHERE f.situation_id = ? AND f.id = ?",
            (situation_id, file_id),
        )
        row = await cur.fetchone()
        return {**dict(row), "readers": list(row["readers"])} if row else None

    async def noc_file_before(self, file_id: int, customer_id: int) -> dict[str, Any] | None:
        """The one before a file: the same name from the same device, in any case of the same one
        customer, with who may read it."""
        cur = await self.conn.execute(
            f"SELECT b.id, b.situation_id, b.content, b.created_at, {_SEEN_BY} "  # nosec B608
            "FROM noc_case_file f "
            "JOIN noc_case_file b ON b.host = f.host AND b.name = f.name AND b.id < f.id "
            "JOIN noc_case_post p ON p.id = b.post_id "
            "WHERE f.id = ? AND f.host <> '' AND b.content IS NOT NULL AND b.kind = f.kind "
            f"AND {WHOSE.format(case='b.situation_id')} = ? ORDER BY b.id DESC LIMIT 1",
            (file_id, customer_id),
        )
        row = await cur.fetchone()
        return {**dict(row), "readers": list(row["readers"])} if row else None

    async def noc_remove_case_file(self, file_id: int, by: str, now: float) -> None:
        """Take a file's bytes out; the row stays, and says who did."""
        await self.conn.execute(
            "UPDATE noc_case_file SET content = NULL, removed_at = ?, removed_by = ? "
            "WHERE id = ? AND removed_at IS NULL",
            (now, by, file_id),
        )

    async def noc_add_readings(
        self, situation_id: int, post_id: int, readings: Sequence[KeptReading], now: float
    ) -> None:
        found = [
            (situation_id, post_id, r.host, r.name, r.label, r.value, r.unit, r.low, r.high, now)
            for r in readings
        ]
        with rows.appliance():  # with their post (`noc_post`)
            await self.conn.executemany(
                "INSERT INTO noc_case_reading (situation_id, post_id, host, name, label, value, "
                "unit, low, high, taken_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                found,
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

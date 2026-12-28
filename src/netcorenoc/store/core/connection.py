"""One asyncpg connection behind the ``sqlite3`` surface the store was written for.

Its transactions are implicit (`db.py` says why). Since ADR #610 each statement also says whose
rows it may touch, when that differs from what the server was last told: the writer is shared by
the engine and by every request, so it cannot be said once for the connection.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator, Iterable, Sequence
from typing import Any

import asyncpg

from netcorenoc.crosscutting.process.finish import to_the_end
from netcorenoc.store.core import rows as whose
from netcorenoc.store.core.errors import OutOfRangeError
from netcorenoc.store.core.sql import arguments, rowcount, translate

__all__ = ["Connection", "Cursor"]

log = logging.getLogger("netcorenoc")


class Cursor:
    """What a statement returned, already fetched: the ``sqlite3`` cursor surface the store uses."""

    __slots__ = ("_next", "_rows", "rowcount")

    def __init__(self, rows: list[asyncpg.Record], rowcount: int) -> None:
        self._rows = rows
        self._next = 0
        self.rowcount = rowcount

    async def fetchone(self) -> asyncpg.Record | None:
        if self._next >= len(self._rows):
            return None
        self._next += 1
        return self._rows[self._next - 1]

    async def fetchall(self) -> list[asyncpg.Record]:
        rows, self._next = self._rows[self._next :], len(self._rows)
        return rows


class Connection:
    """One asyncpg connection behind the ``sqlite3`` surface: execute, executemany, commit.

    ``implicit`` is the writer's behaviour — a write opens a transaction that lasts until
    ``commit()`` or ``rollback()``. A reader is already inside its snapshot and opens nothing.
    """

    def __init__(self, raw: asyncpg.Connection, *, implicit: bool) -> None:
        self.raw = raw
        self._implicit = implicit
        self._open = False
        # ADR #540: the server refused a write because it is a standby now — a failover demoted it
        # under an open connection. Not a statement to retry here: the next rollback reconnects.
        self.demoted = False
        # A statement failed inside the implicit transaction, which PostgreSQL has therefore
        # aborted: nothing more can run in it, and a COMMIT would silently roll it back.
        self._failed = False
        # asyncpg refuses a second operation while one is in flight on the same connection, where
        # SQLite's driver queued it. Callers hold ``store.lock`` for anything that must be atomic;
        # this only keeps two tasks that read without it from colliding on the wire.
        self._busy = asyncio.Lock()
        self.calls = 0  # statements sent: with `_busy`, which one is on the wire (ADR #540)
        # ADR #610: whose rows the server was last told of; None when that is not known, as after a
        # rollback, which may have undone it. Then it is told again: never assumed.
        self._told: str | None = whose.EVERY

    @property
    def in_transaction(self) -> bool:
        return self._open

    async def _begin(self) -> None:
        if self._failed:
            # A block failed and did not roll back. Its work is already lost (PostgreSQL aborted the
            # transaction); carrying on would fail every later holder of `store.lock` instead. Say
            # so, undo it, and continue — the warning names a missing rollback to fix.
            log.warning("a failed transaction was left open on the writer; rolled back")
            self._failed = False
            self._open = False
            self._told = None
            await self.raw.execute("ROLLBACK")
        if self._implicit and not self._open:
            await self.raw.execute("BEGIN")
            self._open = True

    async def _tell(self, asked: str) -> None:
        """Tell the server whose rows the next statement is for, unless it knows (ADR #610)."""
        if asked == self._told:
            return
        self._told = None  # cut short, it may have been heard or not
        try:
            await self.raw.execute("SELECT set_config($1, $2, false)", whose.SETTING, asked)
        except asyncpg.PostgresError:
            self._failed = self._open  # as any statement: the next one undoes the transaction
            raise
        self._told = asked

    async def everyone(self) -> None:
        """Leave the session as a new one: for the appliance."""
        async with self._busy:
            await self._tell(whose.EVERY)

    async def _run(self, text: str, args: Sequence[Any], returns_rows: bool) -> Cursor:
        self.calls += 1
        try:
            if returns_rows:
                rows = await self.raw.fetch(text, *args)
                return Cursor(rows, len(rows))
            status = await self.raw.execute(text, *args)
        except asyncpg.exceptions.DataError as exc:
            # The driver's own refusal to encode an argument ("value out of int32 range"): nothing
            # was sent, so the transaction is as it was. The server's "integer out of range" is
            # another message, and falls through as any other failed statement.
            if "out of int" in str(exc):
                raise OutOfRangeError("a number in the request is out of range") from exc
            self._failed = self._open
            raise
        except asyncpg.PostgresError as exc:
            self._failed = self._open
            self.demoted = self.demoted or isinstance(
                exc, asyncpg.exceptions.ReadOnlySQLTransactionError
            )
            raise
        return Cursor([], rowcount(status))

    async def begin(self) -> None:
        """Open the implicit transaction now, if one is not open (before a ``SET LOCAL``)."""
        async with self._busy:
            await self._begin()

    async def execute(self, sql: str, params: Any = ()) -> Cursor:
        text, names, returns_rows, writes = translate(sql)
        args = arguments(names, params)
        async with self._busy:
            if writes or self._failed:
                await self._begin()
            await self._tell(whose.asked())
            return await self._run(text, args, returns_rows)

    async def executemany(self, sql: str, rows: Iterable[Any]) -> None:
        text, names, _, _ = translate(sql)
        batch = [arguments(names, row) for row in rows]
        if not batch:
            return
        async with self._busy:
            await self._begin()
            await self._tell(whose.asked())
            try:
                # F158: asyncpg cancelled inside ``executemany`` stops sending the batch: the server
                # waits for the rest and the connection for the server, so every later statement on
                # the writer — a stop's drain — waited for ever, holding the schema's lock.
                await to_the_end(self.raw.executemany(text, batch))
            except asyncpg.PostgresError:
                self._failed = True
                raise

    @contextlib.asynccontextmanager
    async def savepoint(self) -> AsyncIterator[None]:
        """A nested transaction: a failure inside undoes the block only and leaves the enclosing
        transaction usable — what SQLite did for any failed statement (`Store.savepoint`)."""
        await self.begin()
        await self.script("SAVEPOINT netcorenoc_block")
        try:
            yield
        except BaseException:
            async with self._busy:
                self._told = None
                await self.raw.execute("ROLLBACK TO SAVEPOINT netcorenoc_block")
                self._failed = False
            raise
        await self.script("RELEASE SAVEPOINT netcorenoc_block")

    async def script(self, sql: str) -> None:
        """Run a fixed, parameterless, multi-statement script in one round trip."""
        async with self._busy:
            await self.raw.execute(sql)

    async def commit(self) -> None:
        async with self._busy:
            if self._failed:
                self._failed = self._open = False
                self._told = None
                await self.raw.execute("ROLLBACK")
                raise asyncpg.exceptions.InFailedSQLTransactionError(
                    "the transaction failed earlier and was rolled back; nothing was committed"
                )
            if self._open:
                self._open = False
                self.calls += 1
                told, self._told = self._told, None  # refused, it takes back what was told in it
                await self.raw.execute("COMMIT")
                self._told = told

    async def abandon(self) -> None:
        """Undo what is open, and leave the session as a new one."""
        await self.rollback()
        await self.everyone()

    async def rollback(self) -> None:
        async with self._busy:
            if self._open:
                self._open = False
                self._failed = False
                self._told = None
                if not self.raw.is_closed():
                    await self.raw.execute("ROLLBACK")

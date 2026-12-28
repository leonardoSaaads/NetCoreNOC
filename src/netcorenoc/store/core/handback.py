"""A pooled connection on its way back to the reader pool (ADR #452; round 4's QA).

`db.py` lends a connection to each `reading()` and `side_write()` block. Whatever the block did, and
however it ended, the connection must come back with no transaction open: the next request would
otherwise run inside a stranger's snapshot, or hold its row locks.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

import anyio
import asyncpg

from netcorenoc.store.core.errors import STORAGE_ERRORS


async def release(raw: asyncpg.Connection) -> bool:
    """What the pool does to a connection coming back: undo a transaction a cancelled block left
    open, and nothing else. asyncpg's default also sends ``RESET ALL``, ``UNLISTEN *``, ``CLOSE
    ALL`` and an advisory unlock — a round trip on every console request for state no block here
    ever leaves (readers and side writes listen to nothing and lock nothing, and whose rows a side
    write was for is put back with :func:`undo`).
    True when it was reset, and so has lost the store's settings (`session.prepare`)."""
    if not raw.is_in_transaction():
        return False
    await raw.reset()
    return True


async def undo(raw: asyncpg.Connection, rollback: Callable[[], Awaitable[None]]) -> None:
    """End a pooled block's transaction, or put its session right, even while its task is being
    cancelled.

    A console request whose client hangs up — the live-events stream above all — is cancelled by
    Starlette through an anyio task group. Two things then defeated the plain ``ROLLBACK`` (round
    4's QA, *Resetting connection with an active transaction* in the log): anyio keeps cancelling
    every ``await`` in the scope until the task leaves it, the cleanup's own included; and a query
    cancelled on the wire leaves asyncpg waiting for the server's acknowledgement, refusing every
    statement until then. Shielded, the rollback finishes; one that fails anyway discards the
    connection, so the pool never takes it back with a transaction open."""
    with anyio.CancelScope(shield=True):
        try:
            await rollback()
        except BaseException as error:
            raw.terminate()
            if not isinstance(error, STORAGE_ERRORS):
                raise

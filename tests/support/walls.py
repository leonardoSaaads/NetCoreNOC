"""The two walls an append-only table stands behind (ADRs #453, #530), for the tests of them.

The suite runs as the appliance runs: through a runtime role that owns nothing (`tools/pgtemp.py`).
An ``UPDATE`` or ``DELETE`` on an append-only table is therefore refused first by the server, for
want of the privilege. That is one wall. The other is the trigger, which refuses even the schema's
owner, who holds every privilege: :func:`assert_append_only` checks both, so a test of the trigger
cannot pass on the privilege alone, nor the other way round.

A test that tampers on purpose — an attacker with the owner's access who drops a trigger first —
uses :func:`owner`: the runtime role could not even try.
"""

from __future__ import annotations

import asyncpg
import pytest

from netcorenoc.store import Store

import pgtemp

__all__ = ["assert_append_only", "owner"]


async def owner(db_url: str) -> asyncpg.Connection:
    """A connection to the test's database as its schema's owner."""
    return await asyncpg.connect(
        pgtemp.owner_url(db_url), server_settings={"search_path": "netcorenoc"}
    )


async def assert_append_only(
    store: Store, db_url: str, sql: str, match: str = "append-only"
) -> None:
    """``sql`` is refused to the runtime role (no privilege) and to the owner (the trigger)."""
    if pgtemp.split_roles():
        with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError):
            await store.conn.execute(sql)
        await store.rollback()  # PostgreSQL aborted the transaction the refusal happened in
    raw = await owner(db_url)
    try:
        with pytest.raises(asyncpg.exceptions.RestrictViolationError, match=match):
            await raw.execute(sql)
    finally:
        await raw.close()

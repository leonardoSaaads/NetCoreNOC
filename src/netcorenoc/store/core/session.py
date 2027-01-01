"""What the server must hold for a store connection: set on it, never only asked for (ADR #575).

A connection can carry settings in its startup packet (asyncpg's ``server_settings``), and a server
reached directly obeys them. **A pooler answers that packet itself.** Supabase's (Supavisor, in
session mode) keeps the search path and drops the rest without a word: the reader's
``statement_timeout`` and, worse, the leader's ``idle_session_timeout`` — the fence that ends the
session of a leader frozen with its node, and frees its lock (ADR #542). PgBouncer refuses the
connection instead. So the packet carries a name, which every pooler takes, and the rest is set in
the first statement: one round trip, the same behind any server.

A pooler may also hand over a server connection someone else has used. ``RESET ALL`` comes first, so
a writer never inherits a reader's ``synchronous_commit = off``. And a provider may limit every
statement (Supabase: 2 minutes, meant for requests): the writer's have no limit, or a migration of a
large table would be cancelled at the same point at each try.
"""

from __future__ import annotations

import hashlib

import asyncpg

from netcorenoc.store.core import rows

__all__ = ["SHARED", "lock_key", "name", "prepare", "settings", "shared"]

SHARED = (
    "the database URL goes through a transaction pooler, which cannot keep one appliance per "
    "schema: use the session pooler (Supabase: port 5432, not 6543; PgBouncer: pool_mode = "
    "session) or a direct connection"
)

#: How soon the server notices that the leader's node is gone (ADR #623): probed after 5 s of
#: silence, given up within 11 s. Without it the system's own limits hold, from minutes to hours,
#: and the lock was free only at the fence, after a minute. A server on a system without one of
#: them, or a socket that is not TCP, leaves it unset.
LOST_PEER = {
    "tcp_keepalives_idle": "5",
    "tcp_keepalives_interval": "2",
    "tcp_keepalives_count": "3",
    "tcp_user_timeout": "11000",
}


def name(*, reader: bool) -> str:
    """How the connection shows in ``pg_stat_activity``."""
    return "netcorenoc-reader" if reader else "netcorenoc"


def settings(schema: str, *, reader: bool, read_timeout_s: float, fence_s: float) -> dict[str, str]:
    """The settings of a reader, or of the writer (``fence_s`` is the appliance's alone)."""
    values = {"application_name": name(reader=reader), "search_path": schema, "timezone": "UTC"}
    values[rows.SETTING] = rows.EVERY  # ADR #610: the appliance's; a request narrows its statements
    if reader:  # a console read that runs away is cancelled, never left holding a snapshot
        values["statement_timeout"] = str(int(read_timeout_s * 1000))
        values["idle_in_transaction_session_timeout"] = str(int(read_timeout_s * 2000))
        # The pool's only writes are a session's or a token's last use (`side_write`). A crash
        # that loses one shortens an idle session and never lengthens it, so those commits do
        # not wait for the WAL flush: one fsync less on every API request.
        values["synchronous_commit"] = "off"
        return values
    values["statement_timeout"] = "0"
    if fence_s:  # ADR #542: a hung leader's session ends, and its lock with it
        ms = str(int(fence_s * 1000))
        values["idle_session_timeout"] = values["idle_in_transaction_session_timeout"] = ms
        values |= LOST_PEER
    return values


async def prepare(raw: asyncpg.Connection, values: dict[str, str]) -> None:
    """Give the session ``values`` and nothing it had before, in one round trip.

    The values are this module's own (a schema name `Database` has checked, numbers, constants), and
    ``SET`` takes no parameters."""
    await raw.execute(
        "RESET ALL; " + "; ".join(f"SET {key} TO '{value}'" for key, value in values.items())
    )


def lock_key(schema: str, purpose: str) -> int:
    """A stable signed 64-bit advisory-lock key for one schema and one purpose."""
    digest = hashlib.sha256(f"netcorenoc:{purpose}:{schema}".encode()).digest()
    return int.from_bytes(digest[:8], "big", signed=True)


async def shared(writer: asyncpg.Connection, other: asyncpg.Connection) -> bool:
    """Whether two connections speak to one server session: a **transaction** pooler, which lends
    one to each transaction. The lock that keeps one appliance per schema belongs to the session, so
    there every appliance would hold it: on Supabase's port 6543 six of six clients did.

    Asked before the lock is taken: a client refused after it left the lock held by the pooler's
    session, and the corrected URL then found the schema in use. Asked a few times, as a busy pooler
    has more than one session to lend. ``other`` is closed."""
    try:
        for _ in range(3):
            pids = [await raw.fetchval("SELECT pg_backend_pid()") for raw in (writer, other)]
            if pids[0] == pids[1]:
                return True
        return False
    finally:
        await other.close()

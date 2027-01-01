"""ADR #575 — a connection that came through a pooler, and the role a managed database lacks.

Supabase's session pooler (Supavisor 2.10, measured) answers the startup packet itself: it keeps
the search path and drops the time limits and `synchronous_commit` without a word, so a frozen
leader kept its lock for ever. And it may hand over a server connection another client used. The
pooler here does both; the store must hold its settings all the same.

A managed database also comes with its owner alone: `db migrate` makes the runtime role, with a
verifier and never the password itself (ADR #576).
"""

from __future__ import annotations

import asyncio
import itertools
import os
import time
from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

import asyncpg
import pytest

from netcorenoc.store import STORAGE_ERRORS, Store, StoreRefusedError
from netcorenoc.store.core import runtime_role, session
from netcorenoc.store.core.failover import NoServerError, connect, targets
from netcorenoc.store.core.runtime_role import RuntimeRoleError, ensure, scram_verifier

import pgtemp

_count = itertools.count(1)
LIMITS = {"connect_timeout_s": 5.0, "tcp_user_timeout_s": 10.0}
SHOWN = (
    "search_path",
    "timezone",
    "statement_timeout",
    "idle_session_timeout",
    "tcp_keepalives_idle",
    "tcp_user_timeout",
    "idle_in_transaction_session_timeout",
    "synchronous_commit",
)


@pytest.fixture
def pooler(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every connection as Supavisor gives it: the packet's settings gone, someone else's left."""
    real = asyncpg.connect

    async def through(*args: Any, **kwargs: Any) -> Any:
        asked = kwargs.pop("server_settings", None)
        raw = await real(*args, **kwargs)
        if asked is not None:  # the store's; the suite's own connections ask for nothing
            assert set(asked) == {"application_name"}, "PgBouncer refuses any other"
            await raw.execute("SET synchronous_commit = off; SET statement_timeout = 7")
        return raw

    monkeypatch.setattr(asyncpg, "connect", through)


async def _shown(raw: Any) -> dict[str, str]:
    return {name: str(await raw.fetchval(f"SHOW {name}")) for name in SHOWN}


@pytest.mark.usefixtures("pooler")
async def test_the_store_holds_its_settings_behind_a_pooler(db_url: str) -> None:
    store = Store(db_url, readers=1, fence_s=60)
    await store.open()
    try:
        writer = await _shown(store._db.writer_raw())
        assert writer["search_path"] == "netcorenoc" and writer["timezone"] == "UTC"
        assert writer["idle_session_timeout"] == "1min", "the fence of ADR #542"
        assert writer["idle_in_transaction_session_timeout"] == "1min"
        # PostgreSQL keeps these for TCP alone: a Unix socket has no node to lose, and reads zero.
        by_tcp = await store._db.writer_raw().fetchval("SELECT inet_server_addr() IS NOT NULL")
        noticed = (writer["tcp_keepalives_idle"], writer["tcp_user_timeout"])
        assert noticed == (("5", "11000") if by_tcp else ("0", "0"))
        assert writer["statement_timeout"] == "0", "a provider's limit would cut a migration"
        assert store._db.pool is not None
        async with store._db.pool.acquire() as raw:
            reader = await _shown(raw)
            await raw.execute("BEGIN")  # a cancelled request's: undone as it goes back
        async with store._db.pool.acquire() as raw:
            assert await _shown(raw) == reader and not raw.is_in_transaction()
        assert reader["statement_timeout"] == "30s"
        assert reader["idle_in_transaction_session_timeout"] == "1min"
        assert reader["synchronous_commit"] == "off" and reader["idle_session_timeout"] == "0"
        own = await store._db.writer_raw().fetchval(
            "SELECT reset_val FROM pg_settings WHERE name = 'synchronous_commit'"
        )
        assert store._db.writer_commit == writer["synchronous_commit"] == own, "not the reader's"
    finally:
        await store.close()


def test_only_the_leaders_session_asks_to_be_missed_in_seconds() -> None:
    """ADR #623: a leader whose node is gone is noticed within 11 s, and not at the fence. A reader
    holds no lock, and a tool's writer (no fence) may be silent for as long as it works."""

    def asked(reader: bool, fence_s: float) -> set[tuple[str, str]]:
        values = session.settings("noc", reader=reader, read_timeout_s=30, fence_s=fence_s)
        return values.items() & session.LOST_PEER.items()

    assert asked(reader=False, fence_s=60) == set(session.LOST_PEER.items())
    assert not asked(reader=True, fence_s=60) and not asked(reader=False, fence_s=0)
    probes = {name: int(value) for name, value in session.LOST_PEER.items()}
    given_up = probes["tcp_keepalives_interval"] * probes["tcp_keepalives_count"]
    assert probes["tcp_keepalives_idle"] + given_up == 11 == probes["tcp_user_timeout"] // 1000


@pytest.mark.usefixtures("pooler")
async def test_a_silent_leader_loses_its_lock_behind_a_pooler(db_url: str) -> None:
    """Its node frozen: the socket is acknowledged and nothing is said. The server ends it."""
    leader = Store(db_url, readers=1, fence_s=1)
    await leader.open()
    leader._guard = None
    heir = Store(db_url, readers=1, fence_s=0)
    tried = asyncio.Event()

    async def wait() -> None:
        tried.set()
        await asyncio.sleep(0.1)

    heir.standby = wait
    started = time.monotonic()
    try:
        await asyncio.wait_for(heir.open(), 10)  # refused for ever without the fence
        assert tried.is_set() and time.monotonic() - started < 8
    finally:
        await heir.close()
        await leader.close()


async def test_a_transaction_pooler_is_refused(
    db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It lends one server session to everyone, and the lock is the session's: six clients of six
    took it on Supabase's port 6543, and two appliances would both have led."""
    real = asyncpg.connection.Connection.fetchval

    asked: list[str] = []

    async def fetchval(self: Any, query: str, *args: Any, **kwargs: Any) -> Any:
        asked.append(query)
        return 7 if "pg_backend_pid" in query else await real(self, query, *args, **kwargs)

    monkeypatch.setattr(asyncpg.connection.Connection, "fetchval", fetchval)
    with pytest.raises(StoreRefusedError, match="transaction pooler"):
        await Store(db_url, readers=1).open()
    assert not [q for q in asked if "advisory_lock" in q], "it would stay with the pooler"
    beside = Store(db_url, readers=1, exclusive=False)  # `db migrate` needs no such lock
    await beside.open()
    await beside.close()


async def test_a_pooler_with_nothing_to_give_is_a_server_that_did_not_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """It says so with the code of a defect, and the standby stopped on it."""

    async def full(*_args: Any, **_kwargs: Any) -> None:
        raise asyncpg.exceptions.InternalServerError("(EMAXCONNSESSION) max clients reached")

    monkeypatch.setattr(asyncpg, "connect", full)
    for url in ("postgresql://pooler/noc", "postgresql://pooler-a,pooler-b/noc"):
        with pytest.raises(NoServerError, match="EMAXCONNSESSION") as refused:
            await connect(targets(url), connect_timeout_s=1, tcp_user_timeout_s=1)
        assert isinstance(refused.value, STORAGE_ERRORS)
    with pytest.raises(NoServerError):  # nor does it say that the role's password is wrong
        monkeypatch.setattr(runtime_role, "connect", _owner_then(connect))
        await ensure("postgresql://owner@pooler/noc", "postgresql://app@pooler/noc", "app")


def _owner_then(rest: Any) -> Any:
    class Owner:
        async def fetchval(self, *_args: Any) -> int:
            return 1

        async def close(self) -> None: ...

    async def opened(hosts: Any, **limits: float) -> Any:
        if "owner@" in hosts[0].dsn:
            return Owner(), hosts[0]
        return await rest(hosts, **(limits or LIMITS))

    return opened


# -- the runtime role -----------------------------------------------------------------------------


@pytest.fixture
async def managed() -> AsyncIterator[tuple[str, str]]:
    """A server's owner that may create roles and is no superuser, and a role name to be made."""
    n = f"{os.getpid()}_{next(_count)}"
    owner, role = f"nc_admin_{n}", f"nc_made_{n}"
    await asyncio.to_thread(
        pgtemp._run, f"CREATE ROLE {owner} LOGIN CREATEROLE NOSUPERUSER PASSWORD 'owner'"
    )
    try:
        yield _url(owner, "owner"), role
    finally:
        await asyncio.to_thread(
            pgtemp._run, f"DROP ROLE IF EXISTS {role}", f"DROP ROLE IF EXISTS {owner}"
        )


def _url(user: str, password: str) -> str:
    parts = urlsplit(pgtemp.server())
    host = parts.netloc.rpartition("@")[2]
    netloc = f"{user}:{quote(password, safe='')}@{host}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, ""))


def test_the_verifier_is_the_one_postgresql_computes() -> None:
    # RFC 7677's example: the password "pencil", its salt and 4096 iterations.
    salt = b"[m\x99h\x9d\x125\x8e\xec\xa0K\x14\x126\xfa\x81"
    assert scram_verifier("pencil", salt) == (
        "SCRAM-SHA-256$4096:W22ZaJ0SNY7soEsUEjb6gQ==$"
        "WG5d8oPm3OtcPnkdi4Uo7BkeZkBFzpcXkuLmtbsT4qY=:"
        "wfPLwcE6nTWhTAmQ7tl2KeoiWGPlZqQxSrmfPwDl2dU="
    )
    for refused in ("", "senha-é", "two\nlines"):
        with pytest.raises(RuntimeRoleError, match="printable ASCII"):
            scram_verifier(refused)


async def test_the_role_is_made_once_and_follows_its_password(
    managed: tuple[str, str], caplog: pytest.LogCaptureFixture
) -> None:
    owner, role = managed
    caplog.set_level("INFO", "netcorenoc")
    await ensure(owner, _url(role, "first/secret@1"), role, **LIMITS)
    assert f"role {role} created" in caplog.text
    raw = await asyncpg.connect(_url(role, "first/secret@1"))
    try:
        attributes = await raw.fetchrow(
            "SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls "
            "FROM pg_roles WHERE rolname = current_user"
        )
        assert attributes is not None and not any(attributes)
    finally:
        await raw.close()
    caplog.clear()
    await ensure(owner, _url(role, "first/secret@1"), role, **LIMITS)
    assert role not in caplog.text, "a role that signs in is left alone"
    await ensure(owner, _url(role, "second"), role, **LIMITS)
    await (await asyncpg.connect(_url(role, "second"))).close()
    assert "secret" not in caplog.text and "second" not in caplog.text


async def test_an_owner_that_may_not_make_it_says_what_to_do(
    managed: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, role = managed
    await ensure(owner, _url(role, "plain"), role, **LIMITS)
    with pytest.raises(RuntimeRoleError, match=r"may not create the role .* as an administrator"):
        await ensure(_url(role, "plain"), _url(f"{role}_x", "p"), f"{role}_x", **LIMITS)
    with pytest.raises(RuntimeRoleError, match="must be the same role"):
        await ensure(owner, _url("postgres.project", "p"), role, **LIMITS)
    # A pooler's name for it, role.project: the server itself knows no such role.
    monkeypatch.setattr(runtime_role, "PATIENCE_S", 0.0)
    with pytest.raises(RuntimeRoleError, match="still cannot sign in"):
        await ensure(owner, _url(f"{role}.project", "plain"), role, **LIMITS)

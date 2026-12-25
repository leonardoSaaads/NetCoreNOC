"""ADR #540 — the appliance follows the PostgreSQL primary across a failover.

What must hold: a URL naming several hosts is tried host by host, each for its own time limit, so a
host that never answers (asyncpg's single timeout, discussion #1071) does not keep the next one from
being tried; with several hosts the writable one is asked for by default; a standby is passed over,
a refused password is not; the socket gives up on a silent peer in seconds; a writer whose server
was demoted under it is replaced at the next rollback; and nothing shown names a credential.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import socket
import time
from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit, urlunsplit

import asyncpg
import pytest

from netcorenoc.crosscutting.process.settings import Settings, SettingsError
from netcorenoc.store import STORAGE_ERRORS, Store
from netcorenoc.store.core import failover
from netcorenoc.store.core.failover import Follower, NoServerError, Target, targets

# -- the URL's hosts ------------------------------------------------------------------------------


def test_one_host_is_given_back_untouched() -> None:
    dsn = "postgresql://app:pw@db.example:6432/noc?sslmode=verify-full"
    assert targets(dsn) == [Target("db.example:6432", dsn)]
    assert targets("postgresql:///noc")[0].label == "localhost:5432"


def test_several_hosts_each_get_their_own_url_and_the_writable_one_is_asked_for(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PGTARGETSESSIONATTRS", raising=False)
    # An IPv6 host is written first: Python's URL parser, and so asyncpg's, refuses it later.
    got = targets("postgresql://app:pw@[fd00::3]:5433,pg-1:5432,pg-2/noc?sslmode=require")
    assert [t.label for t in got] == ["[fd00::3]:5433", "pg-1:5432", "pg-2:5432"]
    for target, netloc in zip(got, ["[fd00::3]:5433", "pg-1:5432", "pg-2:5432"], strict=True):
        parts = urlsplit(target.dsn)
        assert parts.netloc == f"app:pw@{netloc}" and parts.path == "/noc"
        assert parse_qs(parts.query) == {
            "sslmode": ["require"],
            "target_session_attrs": ["read-write"],
        }


def test_a_target_session_attrs_already_chosen_is_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PGTARGETSESSIONATTRS", raising=False)
    (first, _second) = targets("postgresql://a,b/noc?target_session_attrs=primary")
    assert parse_qs(urlsplit(first.dsn).query) == {"target_session_attrs": ["primary"]}
    monkeypatch.setenv("PGTARGETSESSIONATTRS", "any")  # asyncpg reads it too
    (first, _second) = targets("postgresql://a,b/noc")
    assert "target_session_attrs" not in first.dsn


def test_the_query_form_of_the_hosts_is_read_too(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PGTARGETSESSIONATTRS", raising=False)
    got = targets("postgresql://app@/noc?host=pg-1,pg-2&port=5432,5433&sslmode=require")
    assert [t.label for t in got] == ["pg-1:5432", "pg-2:5433"]
    query = parse_qs(urlsplit(got[1].dsn).query)
    assert query["host"] == ["pg-2"] and query["port"] == ["5433"]
    assert query["target_session_attrs"] == ["read-write"] and query["sslmode"] == ["require"]
    one_port = targets("postgresql:///noc?host=a,fd00::2&port=6000")
    assert [t.label for t in one_port] == ["a:6000", "[fd00::2]:6000"]


def test_a_url_no_parser_can_read_is_refused_by_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NETCORENOC_DATABASE_URL", "postgresql://app@pg-1,[fd00::2]:5432/noc")
    with pytest.raises(SettingsError, match=r"write an IPv6 host first|\?host="):
        Settings.from_env()


# -- host by host, with a fake driver --------------------------------------------------------------


class _Raw:
    """What `failover.connect` needs of a connection: nothing past `harden`'s transport probe."""

    _transport = None


def _driver(monkeypatch: pytest.MonkeyPatch, answers: dict[str, BaseException | None]) -> list[str]:
    asked: list[str] = []

    async def connect(dsn: str, *, timeout: float, **_options: Any) -> _Raw:
        host = urlsplit(dsn).netloc.rpartition("@")[2]
        asked.append(host)
        answer = answers[host]
        if answer is not None:
            raise answer
        return _Raw()

    monkeypatch.setattr(asyncpg, "connect", connect)  # what failover calls: asyncpg.connect
    return asked


async def test_a_host_that_is_down_or_a_standby_is_passed_over(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = _driver(
        monkeypatch,
        {
            "pg-1:5432": ConnectionRefusedError(111, "Connection refused"),
            "pg-2:5432": asyncpg.exceptions.TargetServerAttributeNotMatched("standby"),
            "pg-3:5432": None,
        },
    )
    hosts = targets("postgresql://app:pw@pg-1,pg-2,pg-3/noc")
    _raw, target = await failover.connect(hosts, connect_timeout_s=1, tcp_user_timeout_s=30)
    assert target.label == "pg-3:5432" and asked == ["pg-1:5432", "pg-2:5432", "pg-3:5432"]


async def test_the_host_that_answered_last_is_tried_first(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = _driver(monkeypatch, {"pg-1:5432": None, "pg-2:5432": None})
    hosts = targets("postgresql://app:pw@pg-1,pg-2/noc")
    _raw, target = await failover.connect(
        hosts, connect_timeout_s=1, tcp_user_timeout_s=30, preferred="pg-2:5432"
    )
    assert target.label == "pg-2:5432" and asked == ["pg-2:5432"]


async def test_a_refused_password_is_raised_not_tried_on_the_next_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = _driver(
        monkeypatch,
        {"pg-1:5432": asyncpg.exceptions.InvalidPasswordError("bad"), "pg-2:5432": None},
    )
    with pytest.raises(asyncpg.exceptions.InvalidPasswordError):
        await failover.connect(
            targets("postgresql://app:pw@pg-1,pg-2/noc"), connect_timeout_s=1, tcp_user_timeout_s=30
        )
    assert asked == ["pg-1:5432"]


async def test_no_host_answering_names_each_and_no_credential(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _driver(
        monkeypatch,
        {
            "pg-1:5432": TimeoutError(),
            "pg-2:5432": asyncpg.exceptions.CannotConnectNowError(
                "the database system is starting"
            ),
        },
    )
    with pytest.raises(NoServerError) as caught:
        await failover.connect(
            targets("postgresql://app:s3cret@pg-1,pg-2/noc"),
            connect_timeout_s=1,
            tcp_user_timeout_s=30,
        )
    text = str(caught.value)
    assert "pg-1:5432 (TimeoutError)" in text and "pg-2:5432 (CannotConnectNowError" in text
    assert "s3cret" not in text and isinstance(caught.value, STORAGE_ERRORS)


async def test_a_switch_of_primary_is_counted_and_shown_without_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    answers: dict[str, BaseException | None] = {"pg-1:5432": None, "pg-2:5432": None}
    _driver(monkeypatch, answers)
    follow = Follower(
        "postgresql://app:s3cret@pg-1,pg-2/noc", connect_timeout_s=1, tcp_user_timeout_s=30
    )
    await follow.writer(None)
    await follow.writer(None)  # the same primary again: a reconnect, not a switch
    assert follow.server == "pg-1:5432" and follow.switches == 0
    answers["pg-1:5432"] = asyncpg.exceptions.TargetServerAttributeNotMatched("demoted")
    await follow.writer(None)
    status = follow.status()
    assert status["server"] == "pg-2:5432" and status["previous"] == "pg-1:5432"
    assert status["switches"] == 1 and status["switched_at"] is not None
    assert "s3cret" not in repr(status)
    await follow.writer("postgresql://owner:pw@pg-1,pg-2/noc")  # the owner's: not the writer's
    assert follow.server == "pg-2:5432" and follow.switches == 1


# -- the socket ------------------------------------------------------------------------------------


def test_the_socket_gives_up_on_a_silent_peer_in_seconds() -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    class Transport:
        def get_extra_info(self, name: str) -> socket.socket | None:
            return sock if name == "socket" else None

    class Raw:
        _transport = Transport()

    try:
        failover.harden(Raw(), 30.0)
        assert sock.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE) == 1
        if hasattr(socket, "TCP_KEEPIDLE"):
            assert sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE) == 10
            assert sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL) == 5
            assert sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT) == 3
        if hasattr(socket, "TCP_USER_TIMEOUT"):
            assert sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_USER_TIMEOUT) == 30_000
    finally:
        sock.close()
    failover.harden(_Raw(), 30.0)  # no transport: nothing to do


def test_the_time_limits_are_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NETCORENOC_DB_CONNECT_TIMEOUT_S", "3")
    monkeypatch.setenv("NETCORENOC_DB_TCP_USER_TIMEOUT_S", "12.5")
    settings = Settings.from_env()
    assert settings.db_connect_timeout_s == 3.0 and settings.db_tcp_user_timeout_s == 12.5
    monkeypatch.setenv("NETCORENOC_DB_CONNECT_TIMEOUT_S", "0")
    with pytest.raises(SettingsError, match="DB_CONNECT_TIMEOUT_S"):
        Settings.from_env()


# -- against the real server -----------------------------------------------------------------------


def _own(url: str) -> tuple[str, str]:
    """The test database's host and port: in the URL's netloc, or in its query — CI's database is
    a Unix socket, `postgresql://user@/db?host=/tmp/…` — with libpq's default port when unnamed."""
    parts = urlsplit(url)
    hostport = parts.netloc.rpartition("@")[2]
    if not hostport:
        query = dict(parse_qsl(parts.query))
        return query.get("host", "localhost"), query.get("port", "")
    host, sep, port = hostport.rpartition(":")
    return (host, port) if sep and not hostport.endswith("]") else (hostport, "")


def _with_hosts(url: str, *hosts: tuple[str, str], query: str = "") -> str:
    """``url`` naming ``hosts`` in libpq's query form (``host=a,b&port=1,2``), which takes a Unix
    socket as well as an address; its other parameters (CI's ``options``) are kept."""
    parts = urlsplit(url)
    userinfo = parts.netloc.rpartition("@")[0]
    default = os.environ.get("PGPORT", "5432")
    rest = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if k not in ("host", "port")
    ]
    rest += [
        ("host", ",".join(h for h, _ in hosts)),
        ("port", ",".join(p or default for _, p in hosts)),
    ]
    rest += parse_qsl(query)
    netloc = f"{userinfo}@" if userinfo else ""
    return urlunsplit((parts.scheme, netloc, parts.path, urlencode(rest), ""))


def _name(url: str) -> str:
    """How the store names the test database's one host (``host:port``, or a socket's directory)."""
    return targets(url)[0].label


@contextlib.asynccontextmanager
async def _silent_server() -> AsyncIterator[tuple[str, str]]:
    """A host that accepts the TCP connection and never says a word: a hung or partitioned server,
    the case a single timeout over every host gets wrong."""
    held: list[asyncio.StreamWriter] = []

    async def hold(_reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        held.append(writer)

    server = await asyncio.start_server(hold, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        yield "127.0.0.1", str(port)
    finally:
        for writer in held:
            writer.close()
        server.close()
        await server.wait_closed()


async def test_a_host_that_never_answers_costs_its_own_time_limit_not_the_whole_attempt(
    db_url: str,
) -> None:
    async with _silent_server() as silent:
        store = Store(_with_hosts(db_url, silent, _own(db_url)), connect_timeout_s=0.5)
        started = time.monotonic()
        await store.open()
        try:
            took = time.monotonic() - started
            status = store.failover_status()
            assert status["server"] == _name(db_url) and status["hosts"][0] == ":".join(silent)
            assert took < 5.0, f"the second host waited {took:.1f}s behind the silent one"
            async with store.lock:
                await store.set_meta("ha.probe", "1")
                await store.commit()
        finally:
            await store.close()


async def test_a_primary_is_passed_over_when_a_standby_is_asked_for(db_url: str) -> None:
    dsn = _with_hosts(
        db_url, ("127.0.0.1", "1"), _own(db_url), query="target_session_attrs=standby"
    )
    with pytest.raises(NoServerError, match=r"\(a standby\)|ConnectionRefused") as caught:
        await failover.connect(targets(dsn), connect_timeout_s=2, tcp_user_timeout_s=30)
    assert f"{_name(db_url)} (a standby)" in str(caught.value)
    password = urlsplit(db_url).password
    assert not password or password not in str(caught.value)


async def test_a_writer_whose_server_turned_read_only_is_replaced_at_the_next_rollback(
    store: Store,
) -> None:
    """A failover that demotes the primary under an open connection: the server now refuses every
    write (``read_only_sql_transaction``). The store must not retry on that connection forever."""
    async with store.lock:
        await store._db.writer_raw().execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        with pytest.raises(asyncpg.exceptions.ReadOnlySQLTransactionError):
            await store.set_meta("ha.probe", "1")
        assert store._db.writer is not None and store._db.writer.demoted
        await store.rollback()
        assert store.reconnects == 1, "replaced, not rolled back on the read-only connection"
        await store.set_meta("ha.probe", "2")
        await store.commit()
        assert await store.get_meta("ha.probe") == "2"


async def test_a_rollback_with_no_writable_server_yet_waits_for_the_next_statement(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Measured in the lab (ADR #540): mid-failover, the rollback's reconnect found the old primary
    gone and the standby not yet promoted, and raised from inside the engine's error handling — the
    engine stopped, and the spool blamed the trap in flight. A rollback abandons a transaction that
    is gone anyway: it must return, and the next statement try again."""
    real = store._db.connect
    attempts = {"n": 0}

    async def nobody(*args: Any, **kwargs: Any) -> Any:
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise NoServerError("no database host answered as asked: pg1:5432 (a standby)")
        return await real(*args, **kwargs)

    monkeypatch.setattr(store._db, "connect", nobody)
    async with store.lock:
        store._db.writer_raw().terminate()
        await store.rollback()  # no primary yet: returns, the connection still closed
        assert attempts["n"] == 1 and store._db.writer_raw().is_closed()
        with pytest.raises(STORAGE_ERRORS):
            await store.set_meta("ha.probe", "1")
        await store.rollback()  # promoted now: the next try reconnects
        await store.set_meta("ha.probe", "1")
        await store.commit()
        assert attempts["n"] == 2 and await store.get_meta("ha.probe") == "1"


class _Wire:
    """A writer's connection as the guard sees it: open until cut."""

    def __init__(self) -> None:
        self.cut = False

    def is_closed(self) -> bool:
        return self.cut

    def terminate(self) -> None:
        self.cut = True

    async def close(self, timeout: float = 0) -> None:
        return None


async def _guarded(
    monkeypatch: pytest.MonkeyPatch, statements: list[int], answers: bool, dsn: str | None = None
) -> tuple[Follower, _Wire, list[list[str]]]:
    """Run the guard over ``statements`` (one per look) with the other hosts answering or not."""
    follow = Follower(
        dsn or "postgresql://app@pg1:5432,pg2:5432/noc", connect_timeout_s=1, tcp_user_timeout_s=1
    )
    follow.server = "pg1:5432"
    wire, asked, looks = _Wire(), [], iter(statements)

    async def ask(hosts: list[Target], **_: Any) -> tuple[Any, Target]:
        asked.append([t.label for t in hosts])
        if not answers:
            raise NoServerError("no database host answered as asked: pg2:5432 (a standby)")
        return _Wire(), hosts[0]

    monkeypatch.setattr(failover, "connect", ask)

    def in_flight() -> tuple[Any, int]:
        statement = next(looks, None)
        if statement is None:
            raise asyncio.CancelledError  # every look taken: the guard stops here
        return wire, statement

    with contextlib.suppress(asyncio.CancelledError):
        await follow.guard(in_flight, every_s=0.001)
    return follow, wire, asked


async def test_a_writer_stuck_on_a_server_another_host_replaced_is_cut(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Measured in the lab (ADR #540): the primary frozen — processes stopped, its kernel still
    acknowledging — and the standby promoted in 9 s; the writer waited on the frozen server 66 s
    more. The same statement at two looks, and another host answering as the primary: the writer's
    connection is cut, and that host is tried first when the store reconnects."""
    follow, wire, asked = await _guarded(monkeypatch, [7, 7], answers=True)
    assert wire.cut and follow.fenced == 1 and asked == [["pg2:5432"]]
    assert follow.status()["fenced"] == 1 and follow._hint == "pg2:5432"


async def test_a_long_statement_on_the_real_primary_is_left_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No other host is the primary: the statement is only slow (a retention purge), and the guard
    never interrupts it — a client-side time limit would have, and failed it every night."""
    follow, wire, asked = await _guarded(monkeypatch, [7, 7, 7, 7], answers=False)
    assert not wire.cut and follow.fenced == 0 and asked == [["pg2:5432"], ["pg2:5432"]]


async def test_a_busy_writer_whose_statements_change_asks_no_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Statements that finish between looks, or none in flight: nothing to ask, nothing cut."""
    follow, wire, asked = await _guarded(monkeypatch, [1, 2, 0, 3, 4, 0, 0], answers=True)
    assert not wire.cut and follow.fenced == 0 and asked == []


async def test_a_url_of_one_host_has_no_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    _, wire, asked = await _guarded(
        monkeypatch, [7, 7], answers=True, dsn="postgresql://app@pg1:5432/noc"
    )
    assert not wire.cut and asked == []


async def test_the_writer_reports_the_statement_on_its_wire(store: Store) -> None:
    """What the guard reads: the writer's connection and a number that changes with each statement,
    0 while none is in flight."""
    raw, idle = store._db.in_flight()
    assert raw is store._db.writer_raw() and idle == 0
    seen: list[int] = []
    async with store.lock:
        for _ in range(2):
            slow = asyncio.create_task(store.conn.execute("SELECT pg_sleep(0.3)"))
            await asyncio.sleep(0.1)
            seen.append(store._db.in_flight()[1])
            await slow
        await store.rollback()
    assert 0 < seen[0] < seen[1] and store._db.in_flight()[1] == 0

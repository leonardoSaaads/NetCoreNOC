#!/usr/bin/env python3
"""Throwaway PostgreSQL databases for the test suite, `make eval` and the benchmarks (ADR #452).

Where SQLite gave every test a file in ``tmp_path`` and the evaluation an in-memory database, the
store now needs a server. This module finds one and makes databases on it quickly:

1. ``NETCORENOC_TEST_DATABASE_URL`` — a server and a role that may ``CREATE DATABASE`` (CI's
   test database, ``docker compose --profile test up -d --wait postgres-test``, a developer's own);
2. otherwise a **private cluster** started from the local PostgreSQL binaries (``pg_ctl``, found
   on ``PATH`` or under ``/usr/lib/postgresql/*/bin``) in a temporary directory, listening on a
   Unix socket only, with ``fsync`` off — it is deleted when the process exits.

Each database is a copy of a **template** migrated once per process, so a test pays for a
``CREATE DATABASE ... TEMPLATE`` (tens of milliseconds), not for the schema. Names carry the
process id, and :func:`cleanup` drops whatever this process made.

A database is used **as the appliance uses one** (ADR #530): its schema is owned and migrated by
one role, and the URL handed out connects as another that owns nothing and holds only what
``grant_runtime`` gives it (ADR #453). Both are ``NOLOGIN`` roles of this process, taken with
``options=-c role=…`` on the server's own connection, so no password is involved. One role
owning everything once hid a revoked ``UPDATE`` from the whole suite while the NOC stopped in
production; ``NETCORENOC_TEST_ROLES=single`` restores it for a server where roles cannot be made::

    with pgtemp.database() as dsn:      # a fresh, migrated, empty database
        store = Store(dsn)

    python tools/pgtemp.py              # print the server's URL, password masked (starting a
                                        # cluster if needed)
"""

from __future__ import annotations

import asyncio
import atexit
import contextlib
import glob
import itertools
import os
import shutil
import subprocess  # nosec B404 - starts the local PostgreSQL binaries, no shell
import sys
import tempfile
import threading
from collections.abc import Callable, Coroutine, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

ENV = "NETCORENOC_TEST_DATABASE_URL"
ROLES_ENV = "NETCORENOC_TEST_ROLES"

_server: str | None = None
_template: str | None = None
_roles: tuple[str, str] | None = None
_made: list[str] = []
_counter = itertools.count(1)


def _binaries() -> Path | None:
    found = shutil.which("pg_ctl")
    if found:
        return Path(found).parent
    candidates = sorted(glob.glob("/usr/lib/postgresql/*/bin/pg_ctl"), reverse=True)
    return Path(candidates[0]).parent if candidates else None


def _local_cluster() -> str:
    """Start a private cluster from the local binaries; its URL as a superuser."""
    bindir = _binaries()
    if bindir is None:
        raise RuntimeError(
            f"no PostgreSQL to test against: set {ENV} to a server where this role may CREATE "
            "DATABASE (docker compose --profile test up -d --wait postgres-test), or install "
            "PostgreSQL 18"
        )
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        raise RuntimeError(f"PostgreSQL refuses to run as root: set {ENV} to a running server")
    root = Path(tempfile.mkdtemp(prefix="netcorenoc-pg-"))
    data, socket = root / "data", root / "s"
    socket.mkdir()
    subprocess.run(  # nosec B603 - a fixed binary, fixed arguments
        [str(bindir / "initdb"), "-D", str(data), "-U", "postgres", "--auth=trust", "-E", "UTF8"],
        check=True,
        capture_output=True,
    )
    options = (
        f"-k {socket} -c listen_addresses='' -c fsync=off -c synchronous_commit=off "
        "-c full_page_writes=off -c max_connections=200"
    )
    subprocess.run(  # nosec B603 - a fixed binary, fixed arguments
        [
            str(bindir / "pg_ctl"),
            "-D",
            str(data),
            "-o",
            options,
            "-w",
            "-l",
            str(root / "log"),
            "start",
        ],
        check=True,
        capture_output=True,
    )

    def stop() -> None:
        subprocess.run(  # nosec B603 - a fixed binary, fixed arguments
            [str(bindir / "pg_ctl"), "-D", str(data), "-m", "immediate", "stop"],
            check=False,
            capture_output=True,
        )
        shutil.rmtree(root, ignore_errors=True)

    atexit.register(stop)
    return f"postgresql://postgres@/postgres?host={quote(str(socket), safe='')}"


def server() -> str:
    """The URL of the server to make databases on (a role that may ``CREATE DATABASE``)."""
    global _server
    if _server is None:
        _server = os.environ.get(ENV) or _local_cluster()
    return _server


#: ADR #453: the key a throwaway database's sealed values and audit seals are made with — fixed, so
#: a tool's output never depends on a random one. Never an appliance's key.
THROWAWAY_KEY = b"netcorenoc throwaway key, 32 b!!"


def throwaway_vault() -> None:
    """Load :data:`THROWAWAY_KEY` as the process's secret key, unless it already has one.

    For the tools that run the engine or the store in process against a throwaway database: the
    engine seals each audit row and keys each password hash with the process's key."""
    from netcorenoc.crosscutting.sealing import vault

    try:
        vault.current()
    except vault.VaultError:
        vault.configure(vault.Vault.from_key(THROWAWAY_KEY))


def url_for(name: str) -> str:
    """The server's URL with its database replaced by ``name``."""
    parts = urlsplit(server())
    return urlunsplit((parts.scheme, parts.netloc, "/" + quote(name), parts.query, parts.fragment))


def split_roles() -> bool:
    """Whether databases are used through a runtime role that owns nothing (the default)."""
    return os.environ.get(ROLES_ENV, "split") != "single"


def roles() -> tuple[str, str]:
    """``(owner, runtime)``: this process's two ``NOLOGIN`` roles, made on first use."""
    global _roles
    if _roles is None:
        owner, runtime = f"nc_owner_{os.getpid()}", f"nc_app_{os.getpid()}"
        _run(
            f"DROP ROLE IF EXISTS {runtime}",
            f"DROP ROLE IF EXISTS {owner}",
            f"CREATE ROLE {owner} NOLOGIN",
            f"CREATE ROLE {runtime} NOLOGIN",
        )
        _roles = (owner, runtime)
    return _roles


def as_role(url: str, role: str) -> str:
    """``url`` connecting as ``role`` — ``options=-c role=…``, which asyncpg and libpq (``psql``,
    ``pg_dump``, ``pg_restore``) both read — replacing any role it already names."""
    parts = urlsplit(url)
    query = [q for q in parts.query.split("&") if q and not q.startswith("options=")]
    query.append("options=" + quote(f"-c role={role}", safe=""))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "&".join(query), parts.fragment))


def owner_url(url: str) -> str:
    """The same database as its schema's owner: for a test that must do what the appliance's
    own role may not (tamper with an append-only row, drop a trigger, run DDL)."""
    return as_role(url, roles()[0]) if split_roles() else url


def redact(url: str) -> str:
    """``url`` with its password, if any, replaced by ``***`` — for a log line or a state file."""
    parts = urlsplit(url)
    if parts.password is None:
        return url
    host = parts.netloc.rsplit("@", 1)[-1]
    return urlunsplit(
        (parts.scheme, f"{parts.username}:***@{host}", parts.path, parts.query, parts.fragment)
    )


async def _admin(*statements: str) -> None:
    import asyncpg

    conn = await asyncpg.connect(url_for("postgres"))
    try:
        for statement in statements:
            await conn.execute(statement)
    finally:
        await conn.close()


def _sync(factory: Callable[[], Coroutine[Any, Any, None]]) -> None:
    """Run a coroutine to completion from synchronous code — in a thread of its own when the
    caller is already inside an event loop (a fixture of an async test)."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        asyncio.run(factory())
        return
    failure: list[BaseException] = []

    def work() -> None:
        try:
            asyncio.run(factory())
        except BaseException as exc:
            failure.append(exc)

    thread = threading.Thread(target=work)
    thread.start()
    thread.join()
    if failure:
        raise failure[0]


def _run(*statements: str) -> None:
    _sync(lambda: _admin(*statements))


async def _migrate(url: str, owner_dsn: str | None = None) -> None:
    from netcorenoc.store import Store

    store = Store(url, owner_dsn=owner_dsn, readers=1)
    await store.open()
    await store.close()


def _owned_by() -> str:
    return f" OWNER {roles()[0]}" if split_roles() else ""


def _url(name: str) -> str:
    """What a test is given for database ``name``: the runtime role's URL, or the server's."""
    return as_role(url_for(name), roles()[1]) if split_roles() else url_for(name)


def template() -> str:
    """The name of this process's migrated template database, created on first use: migrated by
    its owner and granted to the runtime role, as `db migrate` does on an appliance."""
    global _template
    if _template is None:
        name = f"netcorenoc_tpl_{os.getpid()}"
        _run(f'DROP DATABASE IF EXISTS "{name}"', f'CREATE DATABASE "{name}"{_owned_by()}')
        _made.append(name)
        if split_roles():
            _sync(lambda: _migrate(_url(name), owner_url(url_for(name))))
        else:
            _sync(lambda: _migrate(url_for(name)))
        _template = name
    return _template


def create() -> str:
    """A new database copied from the template; its URL (as the runtime role)."""
    name = f"netcorenoc_t_{os.getpid()}_{next(_counter)}"
    _run(f'CREATE DATABASE "{name}"{_owned_by()} TEMPLATE "{template()}" STRATEGY FILE_COPY')
    _made.append(name)
    return _url(name)


def drop(url: str) -> None:
    """Drop one database this process made, disconnecting whatever still holds it."""
    name = urlsplit(url).path.lstrip("/")
    if name in _made:
        _made.remove(name)
        _run(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@contextlib.contextmanager
def empty_database() -> Iterator[str]:
    """A database with nothing in it — not even the schema — dropped afterwards: what an appliance
    meets on its first boot, where it creates the schema and applies the migrations itself."""
    name = f"netcorenoc_e_{os.getpid()}_{next(_counter)}"
    _run(f'CREATE DATABASE "{name}"')
    _made.append(name)
    try:
        yield url_for(name)
    finally:
        drop(url_for(name))


@contextlib.contextmanager
def database() -> Iterator[str]:
    """A fresh migrated database for the block, dropped afterwards."""
    url = create()
    try:
        yield url
    finally:
        drop(url)


def cleanup() -> None:
    """Drop every database this process made (the template last), then its two roles."""
    global _template, _roles
    names = [n for n in _made if n != _template] + ([_template] if _template else [])
    if names and _server is not None:
        with contextlib.suppress(Exception):
            _run(*(f'DROP DATABASE IF EXISTS "{n}" WITH (FORCE)' for n in names))
    if _roles is not None and _server is not None:
        with contextlib.suppress(Exception):
            _run(*(f"DROP ROLE IF EXISTS {r}" for r in reversed(_roles)))
    _made.clear()
    _template = None
    _roles = None


atexit.register(cleanup)


if __name__ == "__main__":
    print(redact(server()))
    sys.exit(0)

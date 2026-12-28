"""The maintenance CLI's database plumbing: settings, a side-by-side store, backup.

`python -m netcorenoc` (`__main__.py`) runs the commands; this module is how each of them reaches
the appliance's PostgreSQL database (ADR #452). Every command opens the store **without** the
instance lock, so it runs beside a live appliance, and **without** creating the schema — except
``db migrate``, whose job is to create it.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
from collections.abc import Awaitable
from typing import Any

import asyncpg

from netcorenoc.crosscutting.process.dburl import with_setting
from netcorenoc.crosscutting.process.settings import (
    Settings,
    SettingsError,
    redact_url,
    split_password,
)
from netcorenoc.crosscutting.sealing import vault
from netcorenoc.store import OPEN_ERRORS, Store, StoreRefusedError
from netcorenoc.store.core import rows, runtime_role

__all__ = [
    "_backup",
    "_db_migrate",
    "_db_status",
    "_key",
    "_open",
    "_settings",
    "store_for",
]

#: What opening the store can raise that an operator fixes by pointing at the right database: a
#: refused or unreachable server, a role or password it does not accept, a database or schema that
#: is not there.
_OPEN_ERRORS: tuple[type[BaseException], ...] = (
    StoreRefusedError,
    runtime_role.RuntimeRoleError,
    *OPEN_ERRORS,
)


def _settings() -> Settings:
    """The appliance's own database settings, or exit 2 with the sentence that names the bad one."""
    try:
        return Settings.from_env()
    except SettingsError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from exc


def store_for(settings: Settings, *, readers: int, **options: Any) -> Store:
    """A store on the settings' database: the appliance's own, or one of the CLI's (ADR #540 —
    both follow a failover the same way, with the same per-host time limits)."""
    return Store(
        settings.database_url,
        schema=settings.db_schema,
        readers=readers,
        statement_cache_size=settings.db_statement_cache,
        connect_timeout_s=settings.db_connect_timeout_s,
        tcp_user_timeout_s=settings.db_tcp_user_timeout_s,
        fence_s=settings.watchdog_s,  # ADR #542: the appliance's lock; `Store` skips the CLI's
        **options,
    )


def _store(settings: Settings, *, create: bool = False, grant: bool = False) -> Store:
    """A store beside the running appliance: one reader, no instance lock. ``grant``: run the
    migrations as the owner and grant the runtime role (``db migrate``, ADR #453)."""
    return store_for(
        settings,
        readers=1,
        exclusive=False,
        create=create,
        owner_dsn=(settings.database_owner_url or None) if grant else None,
        grant_to=(settings.db_runtime_role or None) if grant else None,
    )


def _key(settings: Settings) -> None:
    """The appliance's secret key (ADR #453). A missing key is refused rather than created: a
    command must not make a key the appliance does not have."""
    path = settings.secret_key_path
    if not path.exists():
        print(
            f"no secret key at {path}: run this where the appliance runs, with its "
            "NETCORENOC_DATA_DIR (or NETCORENOC_SECRET_KEY_FILE) — in Compose, "
            "`docker compose exec netcorenoc python -m netcorenoc ...`.",
            file=sys.stderr,
        )
        raise SystemExit(2)
    try:
        vault.install(path)
    except vault.VaultError as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(2) from exc


async def _open(settings: Settings, *, create: bool = False, grant: bool = False) -> Store:
    store = _store(settings, create=create, grant=grant)
    try:
        await store.open()
    except _OPEN_ERRORS as exc:
        await store.close()
        print(
            f"no NetCoreNOC database at {redact_url(settings.database_url)} (schema "
            f"{settings.db_schema}): {exc}. Set NETCORENOC_DATABASE_URL to the appliance's "
            "database (in the container: docker compose exec netcorenoc python -m netcorenoc ...).",
            file=sys.stderr,
        )
        raise SystemExit(2) from exc
    return store


async def _said(url: str) -> bool:
    """Whether a session opened with ``url`` is one for every customer."""
    raw = await asyncpg.connect(url, timeout=30)
    try:
        said = await raw.fetchval("SELECT current_setting($1, true)", rows.SETTING)
        return bool(said == rows.EVERY)
    finally:
        await raw.close()


def _backup(settings: Settings, target: str) -> int:
    """Dump the live schema to `target` with ``pg_dump``, then read the dump back.

    Safe while the appliance is running: ``pg_dump`` reads one consistent snapshot. The custom
    format is compressed and restores selectively (``pg_restore -d <db> <file>``). Refuses to
    overwrite, so a mistyped target cannot replace an earlier backup. The password travels in the
    child's environment, never on its command line, where ``ps`` would show it.
    """
    import shutil
    import subprocess  # nosec B404 - runs the PostgreSQL client tools, no shell

    if os.path.exists(target):
        print(f"{target!r} already exists; choose a new file name", file=sys.stderr)
        return 2
    dump, restore = shutil.which("pg_dump"), shutil.which("pg_restore")
    if dump is None or restore is None:
        print(
            "pg_dump and pg_restore are needed (the PostgreSQL client tools). With Docker "
            "Compose they run in the postgres container, with the generated password: "
            "docs/operate.md, Backup.",
            file=sys.stderr,
        )
        return 2
    asyncio.run(_close(_open(settings)))  # the schema must be there: an empty dump is no backup
    # ADR #610: the customers' rows are shown to a session that says it is for all of them, and to
    # `pg_dump` only when told that it is subject to that. A pooler may drop what a session says.
    whole = with_setting(settings.database_url, rows.SETTING, rows.EVERY)
    if not asyncio.run(_said(whole)):
        print(
            "the server behind the database URL does not take a session's settings, as through "
            "some poolers: the dump would lack the customers' records. Give a direct connection.",
            file=sys.stderr,
        )
        return 2
    started = time.time()
    url, password = split_password(whole)
    env = {**os.environ, **({"PGPASSWORD": password} if password else {})}
    dumped = subprocess.run(  # nosec B603 - fixed binary, the operator's own URL and file name
        [
            dump,
            "--format=custom",
            "--enable-row-security",
            f"--schema={settings.db_schema}",
            f"--file={target}",
            f"--dbname={url}",
        ],
        check=False,
        env=env,
    )
    if dumped.returncode != 0:
        if os.path.exists(target):  # never leave a partial file that a retry would refuse
            os.remove(target)
        print(f"pg_dump failed (exit {dumped.returncode}); nothing was written", file=sys.stderr)
        return 1
    listing = subprocess.run(  # nosec B603 - fixed binary, the file just written
        [restore, "--list", target], check=False, capture_output=True, text=True
    )
    entries = sum(1 for line in listing.stdout.splitlines() if line and not line.startswith(";"))
    verdict = "ok" if listing.returncode == 0 and entries else "unreadable"
    size = os.path.getsize(target)
    print(f"backup written to {target} ({size} bytes, {entries} entries): {verdict}")
    # ADR #540: recorded, so the appliance knows when the last good backup was.
    from netcorenoc.store.cli.availability import record

    asyncio.run(
        record(
            settings,
            kind="backup",
            tool="pg_dump",
            started_at=started,
            finished_at=time.time(),
            ok=verdict == "ok",
            size=size,
            detail=f"{os.path.basename(target)}: {entries} entries, {verdict}",
        )
    )
    return 0 if verdict == "ok" else 1


async def _close(opening: Awaitable[Store]) -> None:
    await (await opening).close()


async def _db_status(settings: Settings) -> int:
    store = await _open(settings)
    try:
        status = await store.server_status()
    finally:
        await store.close()
    for key, value in status.items():
        print(f"{key:<16} {value}")
    return 0


async def _db_migrate(settings: Settings) -> int:
    """Create the schema when it is missing and apply every pending migration. Idempotent, and safe
    beside a running appliance: each migration runs under its own advisory lock. On a managed
    database it first makes the runtime role, when it is given that role's URL (ADR #576)."""
    store = _store(settings, create=True, grant=True)
    try:
        if settings.db_runtime_url:
            await runtime_role.ensure(
                settings.database_owner_url or settings.database_url,
                settings.db_runtime_url,
                settings.db_runtime_role,
                connect_timeout_s=settings.db_connect_timeout_s,
                tcp_user_timeout_s=settings.db_tcp_user_timeout_s,
            )
        await store.open()
    except _OPEN_ERRORS as exc:
        await store.close()
        print(f"cannot migrate {redact_url(settings.database_url)}: {exc}", file=sys.stderr)
        return 2
    try:
        version = await store.schema_version()
        backup = settings.db_backup_role
        async with store.lock:
            granted = not backup or await store.grant_backup(backup)
        if not granted:
            print(
                f"NETCORENOC_DB_BACKUP_ROLE names {backup}, which this cluster does not have: run "
                "deploy/postgres/20-netcorenoc-backup.sql as its superuser (docs/runbook.md)",
                file=sys.stderr,
            )
    finally:
        await store.close()
    print(f"schema {settings.db_schema} at version {version}: migrations applied")
    return 0

"""Connection lifecycle: open, migrate, check, commit, rollback, close (ADR #452).

The one module that opens and closes the database itself rather than reading it through
:attr:`~netcorenoc.store.core.base.StoreBase.conn`. Migrations are plain SQL files applied at
startup, each in **its own transaction** — PostgreSQL's DDL is transactional, so a script that fails
leaves the schema exactly as it was — under an advisory lock, so two appliances starting against one
database migrate it once. ``schema_migrations`` records each script's version, name and checksum.

The checks are non-fatal by design (F11): a NOC trap sink must keep ingesting, so a database newer
than this release or a migration edited after it was applied is a warning on the console, never a
crash. A second appliance against the same schema is the one refusal: two engines writing one
history would corrupt it, so ``open()`` takes a session advisory lock and fails without it.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import logging
import time
from collections.abc import AsyncIterator
from typing import Any

import asyncpg

from netcorenoc.crosscutting.process import posture
from netcorenoc.store.core import session
from netcorenoc.store.core.base import StoreBase
from netcorenoc.store.core.errors import STORAGE_ERRORS
from netcorenoc.store.core.privileges import grant_backup, grant_runtime
from netcorenoc.store.core.standby import may_try
from netcorenoc.store.core.types import MIGRATIONS_DIR

# `MIGRATIONS_DIR` is re-exported deliberately. It is *defined* in `types.py`, but the code that
# reads it — `_migrate` and `latest_schema_version` — lives here, so this module's namespace is the
# binding a caller substituting the directory must patch. Naming it in `__all__` makes that a
# supported seam rather than an accident of import order.
log = logging.getLogger("netcorenoc")

__all__ = [
    "MIGRATIONS_DIR",
    "MINIMUM_SERVER",
    "STANDBY_GRACE_S",
    "STANDBY_RETRY_S",
    "LifecycleMixin",
    "MissingSchemaError",
    "PendingMigrationsError",
    "StoreRefusedError",
]

#: PostgreSQL 17: WAL summaries for incremental backups, and everything older needs (`UNIQUE NULLS
#: NOT DISTINCT`, SQL-standard function bodies). 18 is what the images ship and CI tests; 17 is
#: accepted for a managed service a release behind.
MINIMUM_SERVER = 170000

#: ADR #542: how often a standby tries again after its connection failed, and how long after a new
#: connection it leaves the instance lock to the leader (`_take_instance`).
STANDBY_RETRY_S = 2.0
STANDBY_GRACE_S = 30.0


class StoreRefusedError(RuntimeError):
    """The server answered and the store will not use it: too old, or a second appliance on one
    schema. A setting to correct, said in one line — never a traceback."""


class MissingSchemaError(StoreRefusedError):
    """The schema is not there, and the store was opened not to create it (the CLI's tools)."""


class PendingMigrationsError(StoreRefusedError):
    """The schema is behind this version and this role may not migrate it (ADR #453)."""


class LifecycleMixin(StoreBase):
    async def grant_backup(self, role: str) -> bool:
        """`privileges.grant_backup`, as the schema's owner (``db migrate``, ADR #540). The caller
        holds the store lock, as for every other method."""
        if not self._owner_dsn:
            return await grant_backup(self._db.writer_raw(), self._db.schema, role)
        owner = await self._db.connect(self._owner_dsn)
        try:
            return await grant_backup(owner, self._db.schema, role)
        finally:
            await owner.close()

    async def open(self) -> None:
        await self._db.open()
        raw = self._db.writer_raw()
        server = int(await raw.fetchval("SHOW server_version_num"))
        if server < MINIMUM_SERVER:
            await self._db.close()
            raise StoreRefusedError(
                f"PostgreSQL {server // 10000} is too old: "
                "NetCoreNOC needs 17 or newer (18 is tested)"
            )
        if self._exclusive:
            if await session.shared(raw, await self._db.connect()):
                await self.close()
                raise StoreRefusedError(session.SHARED)
            await self._take_instance()
            raw = self._db.writer_raw()  # a standby's wait may have replaced the connection
        if not self._create and not await raw.fetchval(
            "SELECT 1 FROM pg_namespace n JOIN pg_class c ON c.relnamespace = n.oid "
            "WHERE n.nspname = $1 AND c.relname = 'schema_migrations'",
            self._db.schema,
        ):
            await self._db.close()
            raise MissingSchemaError(f"schema {self._db.schema!r} has no NetCoreNOC tables")
        role = str(await raw.fetchval("SELECT current_user"))
        if self._owner_dsn:
            owner = await self._db.connect(self._owner_dsn)
            try:
                await self._migrate(owner)
                for grantee in {role, *([self._grant_to] if self._grant_to else [])}:
                    await grant_runtime(owner, self._db.schema, grantee)
            finally:
                await owner.close()
        else:
            await self._migrate(raw)
            if self._grant_to:
                await grant_runtime(raw, self._db.schema, self._grant_to)
        self.owns_schema = bool(
            await raw.fetchval(
                "SELECT pg_has_role(current_user, nspowner, 'USAGE') FROM pg_namespace "
                "WHERE nspname = $1",
                self._db.schema,
            )
        )
        if self.owns_schema and self._exclusive:
            log.warning(
                "the appliance's database role owns schema %s: give it a role that does not, "
                "with NETCORENOC_DATABASE_OWNER_URL for migrations (docs/security.md). Until then "
                "the database itself does not keep the customers apart; the application does",
                self._db.schema,
            )
        self.integrity_warnings.extend(posture.database_warnings(self._db.dsn))
        await self._db.open_readers()
        if self._exclusive:  # ADR #540: the appliance's writer, on a primary that may freeze
            self._guard = asyncio.create_task(self._db.follow.guard(self._db.in_flight))

    async def _take_instance(self) -> None:
        """The schema's instance lock: taken, refused, or **waited for** (ADR #542).

        Without a ``standby`` hook a held lock is refused, as it always was. With one, this
        appliance is a standby: the hook runs between two tries (it waits, hands its spool over,
        reports itself) until the leader's session ends — stopped, or gone with its node — and the
        server frees the lock. A lost connection is replaced and the wait goes on; for
        `STANDBY_GRACE_S` after that **the standby does not try**: a database failover breaks the
        leader's connection too, and an advisory lock is not replicated, so the first to reach
        the new primary would win it. The grace gives it to the leader, which reconnects within
        seconds (`Supervisor.transient_max`), instead of turning every database failover into an
        appliance failover; not for a leader gone with its node (`standby.may_try`, ADR #555).
        """
        key = session.lock_key(self._db.schema, "instance")
        seen, grace = self._db.follow.reconnects, 0.0
        while True:
            if self._db.follow.reconnects != seen:  # here or in the hook's own rollback
                seen, grace = self._db.follow.reconnects, time.monotonic() + STANDBY_GRACE_S
            try:
                if await may_try(grace, self.standby) and await self._db.writer_raw().fetchval(
                    "SELECT pg_try_advisory_lock($1)", key
                ):
                    self.led_since, self.instance_lost = time.time(), False
                    return
                if self.standby is None:
                    await self._db.close()
                    raise StoreRefusedError(
                        f"another NetCoreNOC is already using schema {self._db.schema!r} of this "
                        "database: one appliance per schema (stop it, set NETCORENOC_DB_SCHEMA, "
                        "or NETCORENOC_STANDBY=1 to wait for it as a standby)"
                    )
                await self.standby()
            except STORAGE_ERRORS:
                if self.standby is None:
                    raise
                await asyncio.sleep(STANDBY_RETRY_S)
                with contextlib.suppress(*STORAGE_ERRORS):
                    await self._db.reconnect()

    async def _migrate(self, raw: asyncpg.Connection) -> None:
        """Apply the pending scripts, each in one transaction, and **say which** (DECISIONS #227).

        One line per applied script and one summary line, both at `info`; a boot that applies
        nothing says so at `debug` rather than adding noise to every restart.

        ``raw`` is the writer, or the schema owner's connection (ADR #453). A runtime role that
        owns nothing runs no DDL when the schema is current; with migrations pending it is refused,
        naming the command that applies them.
        """
        try:
            await self._apply_migrations(raw)
        except (
            asyncpg.exceptions.InsufficientPrivilegeError,
            asyncpg.exceptions.InvalidSchemaNameError,  # no USAGE on a schema the owner made
        ) as exc:
            raise PendingMigrationsError(
                f"schema {self._db.schema!r} needs migrations this role may not apply ({exc}): "
                "run `python -m netcorenoc db migrate` as the schema's owner, or set "
                "NETCORENOC_DATABASE_OWNER_URL"
            ) from exc

    async def _apply_migrations(self, raw: asyncpg.Connection) -> None:
        key = session.lock_key(self._db.schema, "migrate")
        async with raw.transaction():
            await raw.execute("SELECT pg_advisory_xact_lock($1)", key)
            # Only when it is missing: `CREATE SCHEMA IF NOT EXISTS` needs CREATE on the database
            # even when the schema exists, and a role a DBA made a schema for need not hold it.
            if not await raw.fetchval(
                "SELECT 1 FROM pg_namespace WHERE nspname = $1", self._db.schema
            ):
                await raw.execute(f'CREATE SCHEMA "{self._db.schema}"')
            if not await raw.fetchval(
                "SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = $1 AND c.relname = 'schema_migrations'",
                self._db.schema,
            ):
                await raw.execute(
                    "CREATE TABLE schema_migrations ("
                    "version integer PRIMARY KEY, name text NOT NULL, checksum text NOT NULL, "
                    "applied_at timestamptz NOT NULL DEFAULT now())"
                )
            done = {
                int(r["version"]): (str(r["name"]), str(r["checksum"]))
                for r in await raw.fetch("SELECT version, name, checksum FROM schema_migrations")
            }
        current = max(done, default=0)
        applied: list[str] = []
        for script in sorted(MIGRATIONS_DIR.glob("*.sql")):
            version = int(script.name.split("_", 1)[0])
            text = script.read_text()
            checksum = hashlib.sha256(text.encode()).hexdigest()
            if version in done:
                if done[version][1] != checksum:
                    self.integrity_warnings.append(
                        f"Migration {script.name} changed after it was applied to this database; "
                        "the schema may not be what this release expects."
                    )
                continue
            async with raw.transaction():
                await raw.execute("SELECT pg_advisory_xact_lock($1)", key)
                if await raw.fetchval(
                    "SELECT 1 FROM schema_migrations WHERE version = $1", version
                ):
                    continue  # another appliance applied it while this one waited for the lock
                log.info("applying migration %s", script.name)
                await raw.execute(text)
                await raw.execute(
                    "INSERT INTO schema_migrations (version, name, checksum) VALUES ($1, $2, $3)",
                    version,
                    script.name,
                    checksum,
                )
            applied.append(script.name)
        newest = int(await raw.fetchval("SELECT COALESCE(MAX(version), 0) FROM schema_migrations"))
        if newest > self.latest_schema_version():
            self.integrity_warnings.append(
                f"The database is at schema {newest}, newer than this release's "
                f"{self.latest_schema_version()}. Run the release that migrated it."
            )
        if applied:
            log.info("schema %d -> %d (%d migration(s) applied)", current, newest, len(applied))
        else:
            log.debug("schema %d, no migrations pending", current)

    @staticmethod
    def latest_schema_version() -> int:
        """The highest migration number on disk (the schema version a healthy DB reaches)."""
        return max((int(p.name.split("_", 1)[0]) for p in MIGRATIONS_DIR.glob("*.sql")), default=0)

    async def schema_version(self) -> int:
        cur = await self.conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations")
        row = await cur.fetchone()
        return int(row[0]) if row else 0

    async def close(self) -> None:
        if self._guard is not None:
            self._guard.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._guard
            self._guard = None
        self.led_since = None
        if self.instance_lost:  # ADR #542: stepping down — nothing more is written or waited for
            if self._db.pool is not None:
                self._db.pool.terminate()
                self._db.pool = None
            if self._db.writer is not None:
                self._db.writer.raw.terminate()
        await self._db.close()

    @property
    def reconnects(self) -> int:
        """How many times the writer's connection was replaced (ADR #540): after one, the commits
        the server had not yet made durable may be gone, and the spool's cursor says which."""
        return self._db.follow.reconnects

    def failover_status(self) -> dict[str, Any]:
        """The URL's hosts, the one the writer is on, and the switches seen (ADR #540)."""
        return self._db.follow.status()

    async def commit(self) -> None:
        await self.conn.commit()

    async def rollback(self) -> None:
        """Abandon the current transaction (F11). The audit chain only advances on commit, so a
        rolled-back batch never breaks it; the engine retries the batch (ADR #450).

        **A lost connection is replaced here**: its transaction is gone already, and the retry
        needs a connection to retry on. The instance lock went with it and is taken again.

        **The id caches go with it.** An element, entity or class first seen inside the
        transaction was cached with the id its INSERT returned, and the rollback removed that row.
        Kept, the cache named a row that did not exist — the next trap from that source failed its
        foreign key — or, once the id was reused, a **different** row, so alarms were filed under
        another element. Found by replaying a rolled-back batch (ADR #450); the caches are only a
        shortcut for an `INSERT ... ON CONFLICT ... RETURNING` that rebuilds them.

        **No server to reconnect to is not an error here** (ADR #540): mid-failover no host is
        writable yet. The transaction is gone either way; the connection stays closed, and the next
        statement fails on it and comes back here to try again. Raised from a rollback, it stopped
        the engine inside its own error handling, and the spool blamed the trap in flight.
        """
        writer = self._db.writer
        with contextlib.suppress(*STORAGE_ERRORS):
            if writer is None or writer.raw.is_closed() or writer.demoted:
                await self._db.reconnect()
                # If another appliance took the schema while this one was disconnected, two
                # writers would interleave one history: stop instead (ADR #453). ADR #542: and
                # leave the connection cut, so that no later statement writes on it unlocked —
                # the next rollback found it open and rolled back, and the writer carried on.
                if (
                    self._exclusive
                    and self.led_since is not None
                    and not await self._db.writer_raw().fetchval(
                        "SELECT pg_try_advisory_lock($1)",
                        session.lock_key(self._db.schema, "instance"),
                    )
                ):
                    self.instance_lost = True
                    self._db.writer_raw().terminate()
                    raise StoreRefusedError(
                        f"lost schema {self._db.schema!r} to another NetCoreNOC while "
                        "reconnecting; stopping rather than writing beside it"
                    )
            else:
                await writer.rollback()
        for cache in (
            self._ne_ids,
            self._entity0_ids,
            self._entity_ids,
            self._class_ids,
            self._touched,
        ):
            cache.clear()

    @contextlib.asynccontextmanager
    async def savepoint(self) -> AsyncIterator[None]:
        """A block whose failure rolls back **only the block** (ADR #452).

        For the capture paths that degrade instead of failing ("a failure here loses the
        annotation, never the trap"). Under SQLite an error left the rest of the transaction
        usable; in PostgreSQL it aborts the whole transaction, so the engine's batch — the traps
        themselves — would go with the annotation. A savepoint keeps the old meaning. The caller
        still catches the exception; this only undoes what the block wrote.
        """
        async with self.conn.savepoint():
            yield

    async def relax_durability(self) -> None:
        """Commit the current transaction **without waiting for its WAL to reach disk**.

        For the engine's batch only (ADR #452). The raw trap stays in the spool until
        :meth:`checkpoint` says the batch is durable, so a power cut that loses the commit loses
        nothing the spool cannot replay — the guarantee SQLite's ``synchronous=NORMAL`` gave, and
        a commit that costs no fsync of its own.
        """
        await self.conn.begin()
        await self.conn.execute("SET LOCAL synchronous_commit = off")

    async def checkpoint(self) -> bool:
        """Make every transaction committed so far durable; True when it is.

        A transaction that takes an id and commits with ``synchronous_commit = on`` returns only
        once the WAL is flushed up to its own commit record — and the WAL is one sequence, so every
        commit before it, relaxed or not, is on disk too. This is what the spool waits for before
        it deletes a segment its cursor has passed (ADR #450). Never inside an open transaction.
        """
        if self.conn.in_transaction:
            return False
        await self.conn.script(
            "BEGIN; SET LOCAL synchronous_commit = on; SELECT pg_current_xact_id(); COMMIT"
        )
        return True

    async def server_status(self) -> dict[str, str]:
        """What `netcorenoc db status` prints: the server, the schema, its version and size."""
        cur = await self.conn.execute(
            "SELECT version() AS server, current_database() AS database, current_user AS role, "
            "current_schema() AS schema"
        )
        row = await cur.fetchone()
        assert row is not None
        status = {key: str(row[key]) for key in ("server", "database", "role", "schema")}
        status["version"] = f"{await self.schema_version()} (this release: "
        status["version"] += f"{self.latest_schema_version()})"
        status["size"] = f"{await self.database_bytes() / 2**20:.1f} MiB"
        return status

    async def database_bytes(self) -> int:
        """Bytes this schema's tables, indexes and TOAST occupy on the server."""
        cur = await self.conn.execute(
            "SELECT COALESCE(SUM(pg_total_relation_size(c.oid)), 0) FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = current_schema() AND c.relkind IN ('r', 'm', 'p')"
        )
        row = await cur.fetchone()
        return int(row[0]) if row else 0

"""The runtime role: what the appliance may do to its schema while it runs (ADR #453).

One role owning every table can alter, drop and truncate them, disable the append-only triggers and
rewrite the audit log — and so can any SQL injection or code-execution bug running as it. The
schema is therefore owned by one role and used by another:

* the **owner** (``NETCORENOC_DATABASE_OWNER_URL``, or ``db migrate`` run as it) creates the schema,
  applies the migrations and grants;
* the **runtime role** (``NETCORENOC_DATABASE_URL``) gets ``SELECT, INSERT, UPDATE, DELETE`` on the
  tables (and ``CONNECT`` where ``PUBLIC`` lacks it), and nothing more: no ``TRUNCATE``,
  ``REFERENCES`` or ``TRIGGER``, no DDL (it owns nothing), no write to ``schema_migrations``, and
  no ``UPDATE`` or ``DELETE`` on the twelve append-only tables — the triggers stay as a second
  wall, and the audit log is pruned only through ``prune_audit_log``, which runs as the owner and
  refuses the recent past.

:func:`grant_runtime` is idempotent and re-run after every migration, so a table a later release
adds is granted the same way. One role doing both (no owner URL) still works, and is reported.
"""

from __future__ import annotations

import asyncpg

__all__ = ["append_only_tables", "grant_runtime"]


async def append_only_tables(raw: asyncpg.Connection, schema: str) -> list[str]:
    """The tables guarded by ``forbid_change()`` on **every** row: no update, no delete, ever.

    A trigger with a ``WHEN`` condition guards some rows only — ``noc_case`` refuses a change to a
    closed case (ADR #524) while every open case is updated all day — so it makes no table
    append-only, and revoking ``UPDATE`` for it would stop the NOC (ADR #530)."""
    rows = await raw.fetch(
        "SELECT DISTINCT c.relname FROM pg_trigger t "
        "JOIN pg_class c ON c.oid = t.tgrelid "
        "JOIN pg_namespace n ON n.oid = c.relnamespace "
        "JOIN pg_proc p ON p.oid = t.tgfoid "
        "WHERE n.nspname = $1 AND p.proname = 'forbid_change' AND t.tgqual IS NULL "
        "ORDER BY c.relname",
        schema,
    )
    return [str(r[0]) for r in rows]


async def grant_runtime(owner: asyncpg.Connection, schema: str, role: str) -> bool:
    """Grant ``role`` the runtime privileges on ``schema``, as its owner. False when ``role`` is
    the owner itself, which needs no grant (and cannot be narrowed)."""
    if role == await owner.fetchval("SELECT current_user"):
        return False
    quoted_schema = await owner.fetchval("SELECT quote_ident($1)", schema)
    quoted_role = await owner.fetchval("SELECT quote_ident($1)", role)
    statements = await _connect_grant(owner, role, quoted_role)
    statements += [
        f"GRANT USAGE ON SCHEMA {quoted_schema} TO {quoted_role}",
        f"REVOKE ALL ON ALL TABLES IN SCHEMA {quoted_schema} FROM {quoted_role}",
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA {quoted_schema} "
        f"TO {quoted_role}",
        f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA {quoted_schema} TO {quoted_role}",
        f"GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA {quoted_schema} TO {quoted_role}",
        f"REVOKE INSERT, UPDATE, DELETE ON {quoted_schema}.schema_migrations FROM {quoted_role}",
    ]
    for table in await append_only_tables(owner, schema):
        quoted_table = await owner.fetchval("SELECT quote_ident($1)", table)
        statements.append(
            f"REVOKE UPDATE, DELETE ON {quoted_schema}.{quoted_table} FROM {quoted_role}"
        )
    async with owner.transaction():
        for statement in statements:
            await owner.execute(statement)  # nosec B608 - identifiers quoted by the server
    return True


async def _connect_grant(owner: asyncpg.Connection, role: str, quoted_role: str) -> list[str]:
    """``CONNECT`` on the database, when ``PUBLIC`` no longer has it (ADR #542): CloudNativePG, and
    any server hardened the same way, revokes it, and the runtime role could not even log in. Only
    the database's owner (or a holder of the grant option) can give it; anyone else leaves it to the
    DBA, and the appliance's start names the missing privilege."""
    if await owner.fetchval(
        "SELECT has_database_privilege($1, current_database(), 'CONNECT')", role
    ) or not await owner.fetchval(
        "SELECT has_database_privilege(current_user, current_database(), "
        "'CONNECT WITH GRANT OPTION')"
    ):
        return []
    quoted_db = await owner.fetchval("SELECT quote_ident(current_database())")
    return [f"GRANT CONNECT ON DATABASE {quoted_db} TO {quoted_role}"]


#: The backup service's one write (migration 0058), by its full signature.
RECORD_FUNCTION = (
    "record_backup_run(text, text, double precision, double precision, boolean, bigint, text)"
)
#: And its one read of a request from the console (migration 0062, ADR #556).
TAKE_FUNCTION = "take_backup_request()"


async def grant_backup(owner: asyncpg.Connection, schema: str, role: str) -> bool:
    """Let the backup service's ``role`` record its runs, and nothing more (ADR #540): ``USAGE`` on
    the schema, ``EXECUTE`` on `record_backup_run` and on `take_backup_request` (the console's
    *Back up now*, ADR #556). Reading for ``pg_dump``
    (``pg_read_all_data``) and streaming WAL (``REPLICATION``) are the cluster's to grant, not the
    schema owner's (deploy/postgres/20-netcorenoc-backup.sql). False when ``role`` does not exist:
    a cluster with no backup service yet."""
    if not await owner.fetchval("SELECT 1 FROM pg_roles WHERE rolname = $1", role):
        return False
    quoted_schema = await owner.fetchval("SELECT quote_ident($1)", schema)
    quoted_role = await owner.fetchval("SELECT quote_ident($1)", role)
    async with owner.transaction():
        await owner.execute(f"GRANT USAGE ON SCHEMA {quoted_schema} TO {quoted_role}")
        for function in (RECORD_FUNCTION, TAKE_FUNCTION):
            await owner.execute(  # nosec B608 - identifiers quoted by the server
                f"GRANT EXECUTE ON FUNCTION {quoted_schema}.{function} TO {quoted_role}"
            )
    return True

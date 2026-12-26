"""The runtime role on a database someone else runs (ADR #576).

The appliance runs as a role that owns nothing (ADR #453, `privileges`). The bundled server creates
it as it is initialised and CloudNativePG keeps it; a managed database — Supabase, RDS, Cloud SQL —
has only the owner its provider made. ``db migrate``, running as that owner, makes the role here,
before it grants it anything, and gives it the password the appliance will use.

**The password never travels and is never logged.** The server gets the SCRAM verifier, computed
here as ``psql``'s ``\\password`` does: a provider that logs DDL (Supabase does) would keep a clear
password in its logs. A role that signs in already is left alone, so an upgrade changes nothing, and
a pooler that keeps the credentials it has seen is not made to look for new ones.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import logging
import secrets
import time
from urllib.parse import unquote, urlsplit

import asyncpg

from netcorenoc.store.core.failover import NoServerError, connect, targets

__all__ = ["RuntimeRoleError", "ensure", "scram_verifier"]

log = logging.getLogger("netcorenoc")

#: PostgreSQL's own default (``scram_iterations``).
ITERATIONS = 4096
#: How long a pooler may take to learn of a role or a password that has just changed.
PATIENCE_S = 45.0


class RuntimeRoleError(RuntimeError):
    """The role is not usable and this owner cannot make it so: what is wrong, in one sentence."""


def scram_verifier(password: str, salt: bytes | None = None) -> str:
    """What PostgreSQL keeps of ``password``: ``SCRAM-SHA-256$<iterations>:<salt>$<keys>``.

    Printable ASCII only: other characters are normalised (SASLprep) by each client in its own way,
    and a verifier made of other bytes would refuse the right password."""
    if not password or not password.isascii() or not password.isprintable():
        raise RuntimeRoleError("the runtime role's password must be printable ASCII, and not empty")
    salt = salt or secrets.token_bytes(16)
    salted = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    stored = hashlib.sha256(hmac.digest(salted, b"Client Key", "sha256")).digest()
    server = hmac.digest(salted, b"Server Key", "sha256")
    s, k, v = (base64.b64encode(part).decode() for part in (salt, stored, server))
    return f"SCRAM-SHA-256${ITERATIONS}:{s}${k}:{v}"


async def _refusal(dsn: str, limits: dict[str, float]) -> Exception | None:
    """None when the runtime role signs in; otherwise what the server or the pooler answered."""
    try:
        raw, _target = await connect(targets(dsn), **limits)  # type: ignore[arg-type]
    except (asyncpg.PostgresError, NoServerError) as exc:
        return exc
    await raw.close()
    return None


def _wrong_password(refused: Exception) -> bool:
    """Not a pooler with no connection left, nor a server starting: those say nothing of it."""
    return isinstance(
        refused, asyncpg.InvalidAuthorizationSpecificationError
    ) or "EAUTHQUERY" in str(refused)  # Supavisor: it finds no password for the role


async def ensure(owner_dsn: str, runtime_dsn: str, role: str, **limits: float) -> None:
    """Make ``role`` one that signs in with ``runtime_dsn``'s password, as the owner.

    ``limits``: ``connect_timeout_s`` and ``tcp_user_timeout_s``. A server that cannot be reached
    raises what `failover.connect` raised."""
    parts = urlsplit(runtime_dsn)
    user = unquote(parts.username or "")
    if user != role and not user.startswith(f"{role}."):  # a pooler's name: role.project
        raise RuntimeRoleError(
            f"NETCORENOC_DB_RUNTIME_URL signs in as {user!r}, and the grants go to {role!r} "
            "(NETCORENOC_DB_RUNTIME_ROLE): they must be the same role"
        )
    owner, _target = await connect(targets(owner_dsn), **limits)  # type: ignore[arg-type]
    try:
        exists = await owner.fetchval("SELECT 1 FROM pg_roles WHERE rolname = $1", role)
        if exists:
            refused = await _refusal(runtime_dsn, limits)
            if refused is None:
                return
            if not _wrong_password(refused):
                raise refused
        quoted = await owner.fetchval("SELECT quote_ident($1)", role)
        verifier = scram_verifier(unquote(parts.password or ""))
        if exists:
            statement = f"ALTER ROLE {quoted} LOGIN PASSWORD '{verifier}'"
        else:
            statement = (
                f"CREATE ROLE {quoted} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION "
                f"PASSWORD '{verifier}'"
            )
        try:
            await owner.execute(statement)  # nosec B608 - quoted by the server; base64
        except asyncpg.exceptions.InsufficientPrivilegeError as exc:
            what = "change the password of" if exists else "create"
            why = " ".join(str(exc).split())  # with the server's DETAIL, on one line
            raise RuntimeRoleError(
                f"this owner may not {what} the role {role} ({why}): do it as an administrator of "
                "the database, then run this again (docs/configure.md, Two roles)"
            ) from exc
    finally:
        await owner.close()
    log.info("role %s %s", role, "has its password" if exists else "created")
    deadline = time.monotonic() + PATIENCE_S
    while refused := await _refusal(runtime_dsn, limits):
        if time.monotonic() > deadline:
            raise RuntimeRoleError(f"the role {role} still cannot sign in: {refused}")
        await asyncio.sleep(2)

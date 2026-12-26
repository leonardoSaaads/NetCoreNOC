"""Authentication: scrypt passwords, sessions, service tokens, the login flow.

The lockout after repeated failures is `throttle.py`.

All persistence goes through :class:`~netcorenoc.store.Store`; this module owns the crypto
and the policy. HTTP concerns (cookies, audit rows, responses) live in ``api.py``. The
scrypt cost parameters are module constants so they can be upgraded later (the per-hash
string records the parameters used) — production keeps ``n=2**17`` (asserted by a policy
test); the test suite lowers them for speed via an autouse fixture.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass
from typing import TYPE_CHECKING

from netcorenoc.crosscutting.identity.throttle import LoginThrottle
from netcorenoc.crosscutting.sealing import vault

if TYPE_CHECKING:
    from netcorenoc.store import Store

# scrypt parameters (NIST-aligned; upgradeable). See docs/gates/v0.2-phase-1.md.
# PRODUCTION_SCRYPT_N is the shipped work factor (asserted by a policy test); SCRYPT_N is
# the live value the test suite may lower for speed — production always uses 2**17.
PRODUCTION_SCRYPT_N = 2**17
SCRYPT_N = PRODUCTION_SCRYPT_N
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SCRYPT_MAXMEM = 256 * 1024 * 1024

# Password policy (NIST SP 800-63B): length only, no composition rules, no expiry.
MIN_PASSWORD = 12
MAX_PASSWORD = 128

# Sessions.
COOKIE_NAME = "netcorenoc_session"
IDLE_TIMEOUT_S = 30 * 60
#: A session's idle expiry and a token's last use are written at most this often (ADR #452). A
#: write per request was a transaction per console poll; this one makes an idle session expire
#: up to half a minute early, and "last used" read to the half minute.
TOUCH_EVERY_S = 30.0
ABSOLUTE_TIMEOUT_S = 12 * 60 * 60


_DUMMY_SALT = b"\x00" * 16


# -- passwords -----------------------------------------------------------------------


#: The current scheme: scrypt over the password keyed with the secret key's pepper (ADR #453), so
#: the hashes in a copy of the database cannot be tested offline without the key file, and naming
#: that key (ADR #544), so a rotation knows which hashes still need the previous one. Hashes in the
#: earlier schemes still verify — `scrypt-p1` (keyed, no key named: tried under each key) and
#: `scrypt` (unkeyed, v0.31.0 and earlier) — and a successful sign-in rewrites them in this one.
SCHEME = "scrypt-p2"
KEYED_SCHEME = "scrypt-p1"
LEGACY_SCHEME = "scrypt"
#: In place of a hash: the account signs in through the identity provider (ADR #570). No password
#: verifies against it, whatever scheme a later release adds.
NO_PASSWORD = "!"  # nosec B105 - the absence of one


def _inputs(password: str, scheme: str, kid: str) -> list[bytes]:
    """What scrypt is given, under each key the hash may have been made with."""
    if scheme == LEGACY_SCHEME:
        return [password.encode("utf-8")]
    keyring = vault.current()
    if scheme == SCHEME:
        keyed = keyring.keyed(bytes.fromhex(kid))
        return [] if keyed is None else [keyed.pepper(password)]
    return [v.pepper(password) for v in (keyring, *keyring.previous)]


def hash_password(password: str) -> str:
    """scrypt-p2$<kid>$<n>$<r>$<p>$<salt_b64>$<hash_b64> using the current cost parameters."""
    salt = os.urandom(16)
    keyring = vault.current()
    derived = hashlib.scrypt(
        keyring.pepper(password),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
        maxmem=SCRYPT_MAXMEM,
    )
    salt_b64 = base64.b64encode(salt).decode("ascii")
    hash_b64 = base64.b64encode(derived).decode("ascii")
    kid = keyring.kid.hex()
    return f"{SCHEME}${kid}${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt_b64}${hash_b64}"


def verify_password(password: str, stored: str) -> bool:
    """Constant-time verify against a stored hash, reading its scheme, key and parameters."""
    try:
        parts = stored.split("$")
        scheme, kid = parts[0], (parts.pop(1) if parts[0] == SCHEME else "")
        _, n_s, r_s, p_s, salt_b64, hash_b64 = parts
        if scheme not in (SCHEME, KEYED_SCHEME, LEGACY_SCHEME):
            return False
        n, r, p = int(n_s), int(r_s), int(p_s)
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(hash_b64)
        inputs = _inputs(password, scheme, kid)
    except ValueError, TypeError, IndexError:
        return False
    for given in inputs:  # one, except a `scrypt-p1` hash while a rotation is under way
        derived = hashlib.scrypt(
            given, salt=salt, n=n, r=r, p=p, dklen=len(expected), maxmem=SCRYPT_MAXMEM
        )
        if hmac.compare_digest(derived, expected):
            return True
    return False


def needs_rehash(stored: str) -> bool:
    """True for a hash not made with the key in use: unkeyed (ADR #453), or keyed under no named
    key or a previous one (ADR #544)."""
    return stored != NO_PASSWORD and not stored.startswith(f"{SCHEME}${vault.current().kid.hex()}$")


def dummy_verify(password: str) -> bool:
    """Do one scrypt of equal cost when the user is absent — no timing enumeration."""
    hashlib.scrypt(
        password.encode("utf-8"),
        salt=_DUMMY_SALT,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
        maxmem=SCRYPT_MAXMEM,
    )
    return False


def validate_password(password: str) -> str | None:
    """Return an error message if the password violates policy, else None."""
    if len(password) < MIN_PASSWORD:
        return f"password must be at least {MIN_PASSWORD} characters"
    if len(password) > MAX_PASSWORD:
        return f"password must be at most {MAX_PASSWORD} characters"
    return None


def password_policy() -> dict[str, object]:
    """The policy `validate_password` enforces, in the shape the console renders (v0.15.3).

    **Served rather than restated.** V.2 asks the sign-in card for an indicator that reflects the
    policy *the server actually enforces*; a `12` written into a JavaScript module would be a second
    source of truth about what a valid password is, and the day `MIN_PASSWORD` moved the console
    would confidently show the old bound. This is derived from the same constants
    `validate_password` reads, so there is one.

    `rule` is `"length"` and is the honest part: this project follows NIST SP 800-63B and has **no
    composition requirement at all**. A meter that asked for a digit and a symbol would be inventing
    a rule the appliance does not enforce, which is the same defect in the other direction.
    """
    return {"min": MIN_PASSWORD, "max": MAX_PASSWORD, "rule": "length"}


# -- identity ------------------------------------------------------------------------


@dataclass(frozen=True)
class Principal:
    """A resolved caller: a logged-in user session or a service token."""

    actor: str
    role: str
    kind: str  # "session" | "token"
    user_id: int | None = None
    must_change_password: bool = False
    token_id: int | None = None  # v0.7.0: the service-token row id, for per-principal policy
    #: ADR #508: the super admin — never limited, demoted, disabled or deleted. Read with the
    #: session, from the row the database keeps an enabled admin by constraint.
    is_owner: bool = False

    @property
    def ref(self) -> str | None:
        """The stable key a per-principal governance policy is written against (DECISIONS #62).

        ``user:<user_id>`` or ``token:<token_id>`` — the row identity, not ``actor``. ``actor`` is
        a username *or* a token name, so it is not unique across the two kinds (a user and a token
        may both be called ``backup``) and it is a display string that management endpoints treat
        as cosmetic. Keying authorization on the primary key means a policy row, an audit row's
        ``object_id``, and a session revocation all name the same thing.
        """
        if self.user_id is not None:
            return f"user:{self.user_id}"
        if self.token_id is not None:
            return f"token:{self.token_id}"
        return None

    @property
    def is_token(self) -> bool:
        """Did this caller authenticate with a service token rather than a session? (v0.21.0)

        **The one place "is this an agent?" is decided**, and it is a property of `kind` rather
        than a guess from the actor's name — a user may perfectly well be called `robot`. Phase 2
        is an AI agent reaching this appliance through MCP with a service token, and two things
        turn on the answer: an agent-created maintenance window is **marked** in the API and on
        screen (Part III), and an agent may not confirm a window over six hours that it created
        itself (D6, ADR #370).

        Derived rather than stored, so it cannot drift from the credential that was actually
        presented. `kind` is set by `resolve_bearer` and `resolve_session` and by nothing else.
        """
        return self.kind == "token"


def hash_token(token: str) -> str:
    """SHA-256 hex of a session id or service-token value (never store the value)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def temporary_password() -> str:
    """A password an administrator hands over once (ADR #453): 120 random bits, in 20 characters
    that survive being read aloud or pasted, and inside the length rule `validate_password` keeps.
    """
    return secrets.token_urlsafe(15)


async def open_session(
    store: Store, user_id: int, source_ip: str | None, now: float, *, sso_sid: str | None = None
) -> str:
    """Mint a fresh session (new id every login — fixation defence) and persist its hash.
    ``sso_sid`` is the identity provider's session behind it, when there is one (ADR #570)."""
    token = new_session_token()
    await store.create_session(
        session_hash=hash_token(token),
        user_id=user_id,
        created_at=now,
        last_seen_at=now,
        idle_expiry=now + IDLE_TIMEOUT_S,
        absolute_expiry=now + ABSOLUTE_TIMEOUT_S,
        source_ip=source_ip,
        sso_sid=sso_sid,
    )
    return token


async def resolve_session(
    store: Store, token: str, now: float, *, touch: bool = True
) -> Principal | None:
    """Resolve a session cookie to a Principal, sliding idle expiry; None if invalid.
    ``touch=False`` only checks: no sliding, no deletion of an expired row."""
    row = await store.get_session(hash_token(token))
    if row is None or row["disabled"]:
        return None
    if now > row["absolute_expiry"] or now > row["idle_expiry"]:
        if touch:
            await store.delete_session(row["session_hash"])
        return None
    if touch and now - (row["idle_expiry"] - IDLE_TIMEOUT_S) >= TOUCH_EVERY_S:
        await store.touch_session(row["session_hash"], now, now + IDLE_TIMEOUT_S)
    return Principal(
        actor=row["username"],
        role=row["role"],
        kind="session",
        user_id=int(row["user_id"]),
        must_change_password=bool(row["must_change_password"]),
        is_owner=bool(row.get("is_owner", False)),
    )


async def resolve_bearer(
    store: Store, token: str, now: float, *, touch: bool = True
) -> Principal | None:
    """Resolve a Bearer token to a service-token identity (the legacy shared token was
    removed in v0.3.0, §5.8)."""
    row = await store.get_token(hash_token(token))
    if row is not None and not row["revoked"]:
        last = row["last_used_at"]
        if touch and (last is None or now - last >= TOUCH_EVERY_S):
            await store.touch_token_used(row["token_hash"], now)
        return Principal(actor=row["name"], role=row["role"], kind="token", token_id=int(row["id"]))
    return None


# -- the login flow ------------------------------------------------------------------


#: ADR #574: a right password, on an appliance whose people sign in through the provider.
NOT_HERE = "passwords are for emergencies here: sign in through your organization instead"


@dataclass(frozen=True)
class LoginOutcome:
    status: str  # "second_factor" | "fail" | "locked" | "must_change" | "policy" | "not_here"
    principal: Principal | None = None
    session_token: str | None = None
    message: str | None = None


async def perform_login(
    store: Store,
    throttle: LoginThrottle,
    *,
    username: str,
    password: str,
    new_password: str | None,
    source_ip: str,
    now: float,
    emergency_only: bool = False,
) -> LoginOutcome:
    """Check the password (and make the forced change). A right one opens **no session**: the
    second factor does (ADR #482). Auditing is the caller's job. With ``emergency_only`` a right
    password is refused to everyone but the super admin (ADR #574) — after it is checked, so the
    answer says nothing about an account to someone who does not hold its password.

    Timing and the failure message are identical for "no such user" and "wrong password".
    """
    if throttle.locked_for(username, source_ip, now) > 0:
        return LoginOutcome("locked", message="too many attempts; try again later")
    user = await store.get_user_by_name(username)
    if user is None or user["disabled"] or user["password_hash"] == NO_PASSWORD:
        dummy_verify(password)  # an account of the provider's costs what no account does
        throttle.record_failure(username, source_ip, now)
        return LoginOutcome("fail", message="invalid username or password")
    if not verify_password(password, user["password_hash"]):
        throttle.record_failure(username, source_ip, now)
        return LoginOutcome("fail", message="invalid username or password")

    throttle.record_success(username, source_ip)
    if emergency_only and not user["is_owner"]:
        return LoginOutcome("not_here", message=NOT_HERE)
    user_id = int(user["id"])
    if not user["must_change_password"] and needs_rehash(user["password_hash"]):
        await store.rehash_password(user_id, hash_password(password))  # keyed from now on
    if user["must_change_password"]:
        if not new_password:
            return LoginOutcome("must_change", message="password change required")
        policy = validate_password(new_password)
        if policy is not None:
            return LoginOutcome("policy", message=policy)
        await store.update_user_password(user_id, hash_password(new_password), now)
        await store.revoke_user_sessions(user_id)

    # ADR #482: no session yet. The password is right; the authenticator code comes next
    # (`twostep.begin` / `twostep.finish`), and only that opens the session.
    principal = Principal(actor=username, role=user["role"], kind="session", user_id=user_id)
    return LoginOutcome("second_factor", principal=principal)

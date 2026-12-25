"""Authentication: scrypt passwords, login throttling, sessions, service tokens, bootstrap.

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

# Login throttle: after this many consecutive failures, exponential lockout to a cap.
LOCKOUT_THRESHOLD = 5
LOCKOUT_BASE_S = 1.0
LOCKOUT_MAX_S = 15 * 60.0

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
    return not stored.startswith(f"{SCHEME}${vault.current().kid.hex()}$")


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


# -- login throttle (in-memory, single process; DECISIONS v0.2 #15) ------------------


#: How many usernames / addresses the throttle remembers before it starts forgetting the least
#: dangerous ones. Memory is bounded; **a lockout is never what gets forgotten first** (v0.28.0).
THROTTLE_KEYS = 4096


@dataclass
class _Attempts:
    fails: int = 0
    locked_until: float = 0.0


class LoginThrottle:
    """Per-username and per-source-IP exponential lockout after repeated failures."""

    def __init__(self) -> None:
        self._by_user: dict[str, _Attempts] = {}
        self._by_ip: dict[str, _Attempts] = {}

    @staticmethod
    def _delay(fails: int) -> float:
        if fails < LOCKOUT_THRESHOLD:
            return 0.0
        return float(min(LOCKOUT_BASE_S * (2 ** (fails - LOCKOUT_THRESHOLD)), LOCKOUT_MAX_S))

    def locked_for(self, username: str, source_ip: str, now: float) -> float:
        """Seconds of lockout remaining (0 if the caller may attempt a login)."""
        remaining = 0.0
        for state in (self._by_user.get(username), self._by_ip.get(source_ip)):
            if state is not None:
                remaining = max(remaining, state.locked_until - now)
        return max(0.0, remaining)

    def record_failure(self, username: str, source_ip: str, now: float) -> None:
        for table, key in ((self._by_user, username), (self._by_ip, source_ip)):
            state = table.setdefault(key, _Attempts())
            state.fails += 1
            delay = self._delay(state.fails)
            if delay > 0.0:
                state.locked_until = now + delay
        self._bound(now)

    def record_success(self, username: str, source_ip: str) -> None:
        self._by_user.pop(username, None)
        self._by_ip.pop(source_ip, None)

    def _bound(self, now: float) -> None:
        """Bound memory against username/address churn **without resetting a lockout**.

        Until v0.28.0 this cleared the whole table past 4 096 keys. Failed logins under 4 097
        throwaway usernames — trivially sourced from rotating IPv6 addresses, each under its own
        per-address limit — therefore wiped the backoff on `admin` too, and the guessing resumed
        at full speed. Now the entries that impose nothing go first (below the threshold, or
        with their lock long expired), and only then the locks that end soonest; the 15-minute
        lock on an attacked account outlives a flood of fresh one-second ones.
        """
        for table in (self._by_user, self._by_ip):
            if len(table) <= THROTTLE_KEYS:
                continue
            stale = now - LOCKOUT_MAX_S
            for key in [
                k
                for k, st in table.items()
                if st.fails < LOCKOUT_THRESHOLD or st.locked_until < stale
            ]:
                del table[key]
            if len(table) > THROTTLE_KEYS:
                keep = sorted(table.items(), key=lambda kv: kv[1].locked_until)[-THROTTLE_KEYS:]
                table.clear()
                table.update(keep)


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


async def open_session(store: Store, user_id: int, source_ip: str | None, now: float) -> str:
    """Mint a fresh session (new id every login — fixation defence) and persist its hash."""
    token = new_session_token()
    await store.create_session(
        session_hash=hash_token(token),
        user_id=user_id,
        created_at=now,
        last_seen_at=now,
        idle_expiry=now + IDLE_TIMEOUT_S,
        absolute_expiry=now + ABSOLUTE_TIMEOUT_S,
        source_ip=source_ip,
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


@dataclass(frozen=True)
class LoginOutcome:
    status: str  # "second_factor" | "fail" | "locked" | "must_change" | "policy"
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
) -> LoginOutcome:
    """Check the password (and make the forced change). A right one opens **no session**: the
    second factor does (ADR #482). Auditing is the caller's job.

    Timing and the failure message are identical for "no such user" and "wrong password".
    """
    if throttle.locked_for(username, source_ip, now) > 0:
        return LoginOutcome("locked", message="too many attempts; try again later")
    user = await store.get_user_by_name(username)
    if user is None or user["disabled"]:
        dummy_verify(password)
        throttle.record_failure(username, source_ip, now)
        return LoginOutcome("fail", message="invalid username or password")
    if not verify_password(password, user["password_hash"]):
        throttle.record_failure(username, source_ip, now)
        return LoginOutcome("fail", message="invalid username or password")

    throttle.record_success(username, source_ip)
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

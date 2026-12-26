"""Phase 4.2 / 4.3 — passwords, policy, login throttle, and session lifecycle."""

from __future__ import annotations

import pytest

from netcorenoc.crosscutting.identity import administration, auth, throttle
from netcorenoc.crosscutting.sealing import vault
from netcorenoc.store import Store

import authutil

# -- passwords and policy ------------------------------------------------------------


def test_password_hash_roundtrip_and_format() -> None:
    stored = auth.hash_password("correct horse battery staple")
    assert stored.startswith("scrypt-p2$")
    assert stored.count("$") == 6, "scheme, key, n, r, p, salt, hash"
    assert auth.verify_password("correct horse battery staple", stored)
    assert not auth.verify_password("wrong password here", stored)


def test_a_hash_does_not_verify_without_the_secret_key() -> None:
    """ADR #453: the pepper. A copy of the database without the key file cannot test a guess —
    the same password under another key is a different hash, and verification fails."""
    stored = auth.hash_password("correct horse battery staple")
    previous = vault.current()
    vault.configure(vault.Vault.from_key(bytes(32)))
    try:
        assert not auth.verify_password("correct horse battery staple", stored)
    finally:
        vault.configure(previous)


def _legacy_hash(password: str) -> str:
    """A v0.31.0 hash: scrypt with no pepper."""
    import base64
    import hashlib

    salt = b"\x01" * 16
    derived = hashlib.scrypt(password.encode(), salt=salt, n=auth.SCRYPT_N, r=8, p=1, dklen=32)
    salt_b64, hash_b64 = base64.b64encode(salt).decode(), base64.b64encode(derived).decode()
    return f"scrypt${auth.SCRYPT_N}$8$1${salt_b64}${hash_b64}"


async def test_an_unkeyed_hash_still_signs_in_and_is_rewritten_keyed(store: Store) -> None:
    async with store.lock:
        uid = await store.create_user("old", _legacy_hash(authutil.PW), "viewer", False, 0.0)
        await store.commit()
    async with store.lock:
        outcome = await auth.perform_login(
            store,
            throttle.LoginThrottle(),
            username="old",
            password=authutil.PW,
            new_password=None,
            source_ip="10.0.0.1",
            now=1000.0,
        )
        await store.commit()
    assert outcome.status == "second_factor", "a right password; the code comes next"
    user = await store.get_user(uid)
    assert user is not None and str(user["password_hash"]).startswith("scrypt-p2$")
    assert auth.verify_password(authutil.PW, str(user["password_hash"]))


def test_password_hashes_are_salted_and_unique() -> None:
    assert auth.hash_password("same password 123") != auth.hash_password("same password 123")


def test_verify_rejects_malformed_stored_hash() -> None:
    for bad in ("", "notscrypt$x", "scrypt$a$b$c$d$e", "plain"):
        assert not auth.verify_password("whatever", bad)


def test_password_policy_length_bounds() -> None:
    assert auth.validate_password("short") is not None
    assert auth.validate_password("x" * 11) is not None
    assert auth.validate_password("x" * 12) is None
    assert auth.validate_password("x" * 128) is None
    assert auth.validate_password("x" * 129) is not None


def test_production_scrypt_parameters() -> None:
    """The shipped work factor is n=2**17 (the test suite lowers only the live SCRYPT_N)."""
    assert auth.PRODUCTION_SCRYPT_N == 2**17
    assert (auth.SCRYPT_R, auth.SCRYPT_P, auth.SCRYPT_DKLEN) == (8, 1, 32)
    assert auth.SCRYPT_MAXMEM == 256 * 1024 * 1024


# -- login throttle ------------------------------------------------------------------


def test_throttle_locks_after_five_failures_with_backoff() -> None:
    t = throttle.LoginThrottle()
    now = 1000.0
    for _ in range(4):
        t.record_failure("bob", "10.0.0.1", now)
    assert t.locked_for("bob", "10.0.0.1", now) == 0.0  # 4 failures: not yet locked
    t.record_failure("bob", "10.0.0.1", now)
    first = t.locked_for("bob", "10.0.0.1", now)
    assert first == pytest.approx(1.0)  # 5th failure: 1 s
    t.record_failure("bob", "10.0.0.1", now)
    assert t.locked_for("bob", "10.0.0.1", now) == pytest.approx(2.0)  # then 2 s
    t.record_failure("bob", "10.0.0.1", now)
    assert t.locked_for("bob", "10.0.0.1", now) == pytest.approx(4.0)  # then 4 s


def test_throttle_caps_at_fifteen_minutes() -> None:
    t = throttle.LoginThrottle()
    for _ in range(40):
        t.record_failure("bob", "10.0.0.1", 0.0)
    assert t.locked_for("bob", "10.0.0.1", 0.0) == throttle.LOCKOUT_MAX_S == 900.0


def test_throttle_resets_on_success() -> None:
    t = throttle.LoginThrottle()
    for _ in range(6):
        t.record_failure("bob", "10.0.0.1", 0.0)
    assert t.locked_for("bob", "10.0.0.1", 0.0) > 0
    t.record_success("bob", "10.0.0.1")
    assert t.locked_for("bob", "10.0.0.1", 0.0) == 0.0


def test_throttle_is_per_ip_too() -> None:
    t = throttle.LoginThrottle()
    for _ in range(6):
        t.record_failure("alice", "10.0.0.9", 0.0)  # same IP, one username
    # A different username from the same IP is still throttled by the IP counter.
    assert t.locked_for("mallory", "10.0.0.9", 0.0) > 0


def test_a_username_flood_does_not_reset_a_lockout() -> None:
    """v0.28.0. Past 4 096 usernames the throttle cleared its whole table, so a flood of
    throwaway names from rotating addresses wiped the backoff on the account under attack."""
    t = throttle.LoginThrottle()
    for _ in range(40):
        t.record_failure("admin", "10.0.0.1", 0.0)
    assert t.locked_for("admin", "10.0.0.2", 1.0) > 800.0
    for i in range(throttle.THROTTLE_KEYS + 10):
        ip = f"2001:db8::{i:x}"
        for _ in range(throttle.LOCKOUT_THRESHOLD):
            t.record_failure(f"junk{i}", ip, 1.0)
    assert t.locked_for("admin", "10.0.0.3", 2.0) > 800.0, "the flood reset the lockout"
    assert len(t._by_user) <= throttle.THROTTLE_KEYS and len(t._by_ip) <= throttle.THROTTLE_KEYS


def test_the_rate_limiter_keeps_the_busy_client_when_many_others_appear() -> None:
    from netcorenoc.api.core.perimeter import RateLimiter

    limiter = RateLimiter(capacity=3.0, refill=0.1)
    for _ in range(3):
        assert limiter.allow("attacker", 0.0)
    assert not limiter.allow("attacker", 0.0)
    for i in range(5000):
        limiter.allow(f"10.{i // 65536}.{(i // 256) % 256}.{i % 256}", 0.5)
    assert not limiter.allow("attacker", 0.6), "a crowd of other addresses refilled the bucket"
    assert len(limiter.buckets) <= 4097


# -- login flow: no enumeration ------------------------------------------------------


async def test_login_no_user_enumeration(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    async with authutil.new_client(app) as c:
        no_user = await c.post("/api/login", json={"username": "ghost", "password": "x" * 12})
        bad_pw = await c.post("/api/login", json={"username": "adm", "password": "x" * 12})
    assert no_user.status_code == bad_pw.status_code == 401
    assert no_user.json()["detail"] == bad_pw.json()["detail"]  # identical message


# -- sessions (unit, controlled clock) -----------------------------------------------


async def test_session_idle_expiry(store: Store) -> None:
    async with store.lock:
        uid = await store.create_user("u", auth.hash_password(authutil.PW), "viewer", False, 0.0)
        fresh = await auth.open_session(store, uid, "10.0.0.1", now=1000.0)
        stale = await auth.open_session(store, uid, "10.0.0.1", now=1000.0)
        await store.commit()
    assert await auth.resolve_session(store, fresh, now=1000.0 + 60) is not None
    # An independent session left untouched past the 30-min idle window: rejected + purged.
    assert await auth.resolve_session(store, stale, now=1000.0 + auth.IDLE_TIMEOUT_S + 1) is None
    assert await store.get_session(auth.hash_token(stale)) is None


async def test_session_absolute_expiry(store: Store) -> None:
    async with store.lock:
        uid = await store.create_user("u", auth.hash_password(authutil.PW), "viewer", False, 0.0)
        token = await auth.open_session(store, uid, "10.0.0.1", now=1000.0)
        await store.commit()
    # Keep sliding idle by touching repeatedly, staying under the 12 h absolute cap...
    now = 1000.0
    for _ in range(20):
        now += auth.IDLE_TIMEOUT_S - 60
        assert await auth.resolve_session(store, token, now=now) is not None
    # ...but past 12 h absolute the session dies regardless of recent activity.
    assert (
        await auth.resolve_session(store, token, now=1000.0 + auth.ABSOLUTE_TIMEOUT_S + 1) is None
    )


async def test_session_idle_slides_on_activity(store: Store) -> None:
    async with store.lock:
        uid = await store.create_user("u", auth.hash_password(authutil.PW), "viewer", False, 0.0)
        token = await auth.open_session(store, uid, "10.0.0.1", now=0.0)
        await store.commit()
    # Touch at t=1000 slides idle to 1000+1800; a request at 1000+1700 is still valid.
    assert await auth.resolve_session(store, token, now=1000.0) is not None
    assert await auth.resolve_session(store, token, now=1000.0 + 1700) is not None


# -- sessions (integration) ----------------------------------------------------------


async def test_session_fixation_new_id_each_login(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    async with authutil.new_client(app) as c:
        first = (await authutil.login(c, "viewer")).cookies["netcorenoc_session"]
        second = (await authutil.login(c, "viewer")).cookies["netcorenoc_session"]
    assert first != second  # a fresh id is minted on every login


async def test_logout_revokes_session(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    c = await authutil.client_as(app, "editor")
    try:
        assert (await c.get("/api/me")).status_code == 200
        assert (await c.post("/api/logout")).status_code == 200
        assert (await c.get("/api/me")).status_code == 401  # session gone server-side
    finally:
        await c.aclose()


async def test_password_change_revokes_all_sessions(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    c = await authutil.client_as(app, "editor")
    other = await authutil.client_as(app, "editor")  # a second live session, same user
    try:
        resp = await c.post(
            "/api/password", json={"old_password": authutil.PW, "new_password": "brand-new-pw-9999"}
        )
        assert resp.status_code == 200
        assert (await c.get("/api/me")).status_code == 401
        assert (await other.get("/api/me")).status_code == 401  # the other session too
    finally:
        await c.aclose()
        await other.aclose()


async def test_role_change_revokes_sessions(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    viewer = await authutil.client_as(app, "viewer")
    try:
        async with store.lock:
            row = await store.get_user_by_name("vwr")
        assert row is not None
        assert (
            await admin.post(f"/api/users/{row['id']}/role", json={"role": "editor"})
        ).status_code == 200
        assert (await viewer.get("/api/me")).status_code == 401  # revoked by the role change
    finally:
        await admin.aclose()
        await viewer.aclose()


async def test_session_cookie_flags(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    async with authutil.new_client(app) as c:
        resp = await authutil.login(c, "viewer")
    header = resp.headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=strict" in header and "path=/" in header
    assert "secure" not in header  # no TLS in this app


async def test_secure_cookie_when_tls_enabled(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store, tls_enabled=True)
    async with authutil.new_client(app) as c:
        resp = await authutil.login(c, "viewer")
    assert "secure" in resp.headers["set-cookie"].lower()  # F5: auto-Secure under TLS


# -- bootstrap -----------------------------------------------------------------------


async def test_bootstrap_admin_created_once(store: Store) -> None:
    async with store.lock:
        minted = await administration.bootstrap_admin(store, 0.0)
        again = await administration.bootstrap_admin(store, 0.0)
        await store.commit()
    # v0.15.3: the return carries the USERNAME as well, because recovery may not be able to take
    # `admin` and the startup banner prints what was actually created rather than a constant.
    assert minted is not None and len(minted.password) == administration.BOOTSTRAP_PASSWORD_CHARS
    assert minted.username == "admin", "a clean database must still get the plain name"
    assert again is None  # never re-created, never re-printed
    async with store.lock:
        admin = await store.get_user_by_name("admin")
    assert admin is not None and admin["role"] == "admin" and admin["must_change_password"] == 1


async def test_bootstrap_login_requires_password_change_then_grants_access(store: Store) -> None:
    import asyncio

    from netcorenoc.api import create_app
    from netcorenoc.main import Engine

    engine = Engine(store, asyncio.Queue())
    await engine.start()
    async with store.lock:
        minted = await administration.bootstrap_admin(store, 0.0)
        await store.commit()
    assert minted is not None
    bootstrap_pw = minted.password
    app = create_app(engine, rate_capacity=100000.0)
    async with authutil.new_client(app) as c:
        first = await c.post("/api/login", json={"username": "admin", "password": bootstrap_pw})
        # The session is still withheld until the change, which is what this line is really about.
        # v0.15.3 adds the password policy beside the demand, because this is the one moment the
        # console needs the bounds and has no session to ask `/api/me` for them (#240). Asserted
        # in full rather than by `.get(...)`, so a third key could not appear here unreviewed.
        # ADR #551: and, the account having no recovery address, the admin's own is required.
        assert first.json() == {
            "must_change_password": True,
            "password_policy": {
                "min": auth.MIN_PASSWORD,
                "max": auth.MAX_PASSWORD,
                "rule": "length",
            },
            "recovery_email": "required",
        }
        assert "Set-Cookie" not in first.headers, "a session was minted before the change"
        change = {
            "username": "admin",
            "password": bootstrap_pw,
            "new_password": "a-good-new-pw-1234",
        }
        missing = await c.post("/api/login", json=change)
        assert missing.status_code == 400 and "recovery email" in missing.text, missing.text
        bad = await c.post("/api/login", json={**change, "email": "not an address"})
        assert bad.status_code == 400 and "not an email address" in bad.text
        again = await c.post("/api/login", json={"username": "admin", "password": bootstrap_pw})
        assert again.json()["must_change_password"] is True, "a refused change changed nothing"
        changed = await c.post("/api/login", json={**change, "email": " owner@example.com "})
        # ADR #482: the change is made, and the second step begins — enrolling the authenticator.
        # Still no session: the code from the app is what opens one.
        assert changed.status_code == 200, changed.text
        step = changed.json()
        assert step["second_factor"] == "enroll" and "Set-Cookie" not in changed.headers
        enrolment = step["enrollment"]
        assert len(enrolment["recovery_codes"]) == 10
        assert enrolment["uri"].startswith("otpauth://totp/NetCoreNOC:admin?secret=")
        secret = enrolment["secret"].replace(" ", "")
        assert (await c.get("/api/stats")).status_code == 401
        done = await c.post(
            "/api/login/code", json={"challenge": step["challenge"], "code": authutil.code(secret)}
        )
        assert done.status_code == 200 and done.json()["role"] == "admin"
        assert (await c.get("/api/me")).json()["email"] == "owner@example.com"
        assert done.json()["second_factor"] == "enrolled"
        assert (await c.get("/api/stats")).status_code == 200  # unlocked


async def test_forced_password_change_gate_locks_a_live_session(store: Store) -> None:
    """A live session whose user is flagged must_change is locked to me/password/logout."""
    _engine, _queue, app = await authutil.make_env(store)
    c = await authutil.client_as(app, "editor")
    try:
        async with store.lock:
            row = await store.get_user_by_name("edt")
            assert row is not None
            await store.set_must_change_password(row["id"], True, 0.0)
            await store.commit()
        assert (await c.get("/api/stats")).status_code == 403  # gated
        assert (await c.get("/api/me")).status_code == 200  # allowed
        unlock = await c.post(
            "/api/password", json={"old_password": authutil.PW, "new_password": "another-good-pw-1"}
        )
        assert unlock.status_code == 200
    finally:
        await c.aclose()


async def test_a_session_and_a_token_are_touched_at_most_every_touch_interval(store: Store) -> None:
    """ADR #452: one write per request was a transaction per console poll. The idle expiry and a
    token's last use move at most every `TOUCH_EVERY_S`; a request inside it writes nothing."""
    async with store.lock:
        uid = await store.create_user("u", auth.hash_password(authutil.PW), "viewer", False, 0.0)
        session = await auth.open_session(store, uid, "10.0.0.1", now=0.0)
        await store.create_token(auth.hash_token("t" * 43), "svc", "viewer", "admin", 0.0)
        await store.commit()

    async def idle_expiry() -> float:
        row = await store.get_session(auth.hash_token(session))
        assert row is not None
        return float(row["idle_expiry"])

    async def last_used() -> float | None:
        row = await store.get_token(auth.hash_token("t" * 43))
        assert row is not None
        return None if row["last_used_at"] is None else float(row["last_used_at"])

    for at, expiry, used in (
        (1000.0, 1000.0, 1000.0),  # due: written
        (1000.0 + auth.TOUCH_EVERY_S - 1, 1000.0, 1000.0),  # inside the interval: unchanged
        (1000.0 + auth.TOUCH_EVERY_S, 1000.0 + auth.TOUCH_EVERY_S, 1000.0 + auth.TOUCH_EVERY_S),
    ):
        assert await auth.resolve_session(store, session, now=at) is not None
        assert await auth.resolve_bearer(store, "t" * 43, now=at) is not None
        assert await idle_expiry() == expiry + auth.IDLE_TIMEOUT_S
        assert await last_used() == used


async def test_a_recovery_address_is_offered_to_others_and_never_asked_twice(store: Store) -> None:
    """ADR #551: a person with a temporary password and no address is offered the field and may
    leave it empty; one who has an address is not asked; what is given is theirs from then on."""
    _engine, _queue, app = await authutil.make_env(store)
    async with store.lock:
        quiet = await store.create_user(
            "quiet", auth.hash_password(authutil.PW), "viewer", True, 0.0
        )
        given = await store.create_user(
            "given", auth.hash_password(authutil.PW), "editor", True, 0.0
        )
        known = await store.create_user(
            "known", auth.hash_password(authutil.PW), "admin", True, 0.0
        )
        await store.set_user_email(known, "known@example.com", 0.0)
        await store.commit()
    async with authutil.new_client(app) as c:
        for name, ask in (("quiet", "offered"), ("given", "offered"), ("known", None)):
            first = await c.post("/api/login", json={"username": name, "password": authutil.PW})
            assert first.json()["recovery_email"] == ask, (name, first.json())
        new = {"password": authutil.PW, "new_password": "a-good-new-pw-1234"}
        assert (await c.post("/api/login", json={"username": "quiet", **new})).status_code == 200
        kept = await c.post(
            "/api/login", json={"username": "given", **new, "email": "g@example.com"}
        )
        assert kept.status_code == 200, kept.text
        ignored = await c.post(
            "/api/login", json={"username": "known", **new, "email": "other@example.com"}
        )
        assert ignored.status_code == 200, "an address already set is changed under Your account"
    async with store.reading():
        emails = {
            uid: (await store.get_user(uid) or {}).get("email") for uid in (quiet, given, known)
        }
        audit = [r for r in await store.audit_all() if r["action"] == "profile.update"]
    assert emails == {quiet: None, given: "g@example.com", known: "known@example.com"}
    assert len(audit) == 1 and "g@example.com" not in str(audit), "set, never what it is"

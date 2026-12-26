"""Single sign-on (ADRs #570, #571, #573): the sign-in, what it refuses, and what it may do here.

The provider is `fakeidp.FakeIdp`, over TLS with its own authority: every exchange is a real one.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from netcorenoc.api.access import scope_subject
from netcorenoc.crosscutting.identity import auth
from netcorenoc.crosscutting.sso import fetch, provider
from netcorenoc.crosscutting.sso.rules import GroupRule
from netcorenoc.store import Store

import authutil
import fakeidp
from fakeidp import FakeIdp


@pytest.fixture
def idp() -> Any:
    with FakeIdp() as server:
        yield server


async def _rows(store: Store, action: str) -> list[dict[str, Any]]:
    rows = [r for r in await store.audit_all() if r["action"] == action]
    return [{**r, "details": json.loads(r["details"])} for r in rows]


async def _env(store: Store, idp: FakeIdp, **fields: Any) -> tuple[Any, httpx.AsyncClient]:
    _engine, _queue, app = await authutil.make_env(store)
    await fakeidp.trust(store, idp, **fields)
    return app, authutil.new_client(app)


# -- the sign-in -----------------------------------------------------------------------------------


async def test_a_first_sign_in_makes_the_account_its_groups_give(
    store: Store, idp: FakeIdp
) -> None:
    _app, client = await _env(store, idp)
    landed = await fakeidp.sign_in(client, idp)
    assert (landed.status_code, landed.headers["location"]) == (303, "/")
    cookie = next(c for c in landed.headers.get_list("set-cookie") if auth.COOKIE_NAME in c)
    assert "samesite=strict" in cookie.lower() and "httponly" in cookie.lower()

    me = (await client.get("/api/me")).json()
    assert (me["user"], me["role"], me["sso"]) == ("ana", "editor", "Fake ID")
    assert me["display_name"] == "Ana Souza"
    user = await store.get_user_by_name("ana")
    assert user is not None and user["password_hash"] == auth.NO_PASSWORD
    person = await store.sso_person(int(user["id"]))
    assert person is not None and person["subject"] == "ana-0001"
    assert (person["email"], person["origin"]) == ("ana@isp.example", "sign-in")
    [row] = [r for r in await _rows(store, "login.ok") if r["actor"] == "ana"]
    assert row["details"] == {"second_factor": "amr:otp", "via": "sso"}


async def test_the_request_is_the_code_flow_with_pkce_and_nothing_secret(
    store: Store, idp: FakeIdp
) -> None:
    _app, client = await _env(store, idp, scopes="groups offline")
    await fakeidp.sign_in(client, idp)
    [asked] = idp.asked
    assert asked["response_type"] == "code" and asked["code_challenge_method"] == "S256"
    assert asked["redirect_uri"] == fakeidp.PUBLIC_URL + "/api/login/sso/callback"
    assert asked["scope"] == "openid profile email groups offline"
    assert "prompt" not in asked and fakeidp.CLIENT_SECRET not in str(asked)


async def test_after_signing_out_the_provider_asks_again(store: Store, idp: FakeIdp) -> None:
    _app, client = await _env(store, idp)
    begun = await client.post("/api/login/sso", json={"again": True})
    query = parse_qs(urlsplit(begun.json()["url"]).query)
    assert (query["prompt"], query["max_age"]) == (["login"], ["0"])


async def test_the_role_follows_the_groups_at_every_sign_in(store: Store, idp: FakeIdp) -> None:
    app, client = await _env(store, idp)
    await fakeidp.sign_in(client, idp)
    second = authutil.new_client(app)
    await fakeidp.sign_in(second, idp, groups=["noc-operators", "noc-admins"])
    assert (await second.get("/api/me")).json()["role"] == "admin"
    # A changed role ends the sessions opened under the old one, as an admin's change does.
    assert (await client.get("/api/me")).status_code == 401

    third = authutil.new_client(app)
    landed = await fakeidp.sign_in(third, idp, groups=["sales"])
    assert landed.headers["location"] == "/#/sso/no-access"
    assert (await second.get("/api/me")).status_code == 401  # and out at once everywhere
    user = await store.get_user_by_name("ana")
    assert user is not None and user["disabled"]


async def test_a_groups_reach_is_the_persons(store: Store, idp: FakeIdp) -> None:
    rules = (GroupRule("noc-operators", "editor", brokers=(1,), customers=()),)
    _app, client = await _env(store, idp, rules=rules)
    await fakeidp.sign_in(client, idp)
    user = await store.get_user_by_name("ana")
    document, _row = await scope_subject.active_document(store)
    assert user is not None
    reach = scope_subject.access_of(document, f"user:{user['id']}")
    assert (reach["brokers"], reach["customers"]) == ([1], [])


async def test_the_same_person_under_a_new_username_is_the_same_account(
    store: Store, idp: FakeIdp
) -> None:
    app, client = await _env(store, idp)
    await fakeidp.sign_in(client, idp)
    before = await store.get_user_by_name("ana")
    second = authutil.new_client(app)
    await fakeidp.sign_in(second, idp, preferred_username="ana.souza")
    me = (await second.get("/api/me")).json()
    assert before is not None and me["user"] == "ana.souza"
    after = await store.get_user_by_name("ana.souza")
    assert after is not None and after["id"] == before["id"]


async def test_groups_the_id_token_leaves_out_are_read_from_userinfo(
    store: Store, idp: FakeIdp
) -> None:
    _app, client = await _env(store, idp)
    idp.userinfo = {"sub": "ana-0001", "groups": ["noc-viewers"]}
    await fakeidp.sign_in(client, idp, groups=None)
    assert (await client.get("/api/me")).json()["role"] == "viewer"
    # Another subject's answer is not this person's (OpenID Connect Core §5.3.2).
    idp.userinfo = {"sub": "someone-else", "groups": ["noc-admins"]}
    landed = await fakeidp.sign_in(client, idp, groups=None)
    assert landed.headers["location"] == "/#/sso/no-access"


def _later(seconds: float) -> None:
    """What is held of the provider, that much older."""
    for known in provider._KNOWN.values():
        known.read_at -= seconds


async def test_nobody_is_sent_to_a_provider_that_is_down(store: Store, idp: FakeIdp) -> None:
    _app, client = await _env(store, idp)
    began = await client.post("/api/login/sso", json={})
    assert began.status_code == 200
    provider_side = idp.discovery
    idp.discovery = {"issuer": "https://elsewhere.example"}
    _later(provider.RECENT_S + 1)
    refused = await client.post("/api/login/sso", json={})
    assert refused.status_code == 502
    assert "elsewhere" not in refused.text and "localhost" not in refused.text, "said to anyone"
    # Whoever left while it answered still comes back: that needs no fresh document.
    landed = await client.get(idp.authorize(began.json()["url"]))
    assert landed.headers["location"] == "/"
    idp.discovery = provider_side
    assert (await client.post("/api/login/sso", json={})).status_code == 200


async def test_a_silent_provider_holds_up_nobody_else(
    store: Store, idp: FakeIdp, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It takes the connection and says nothing: a password still signs in at once, and those who
    asked after the first are told without waiting out a timeout of their own."""
    app, client = await _env(store, idp)
    monkeypatch.setattr(fetch, "TIMEOUT_S", 1.5)
    idp.speaks.clear()
    waiting = [asyncio.create_task(client.post("/api/login/sso", json={})) for _ in range(8)]
    await asyncio.sleep(0.2)
    began = time.monotonic()
    assert (await authutil.login(authutil.new_client(app), "viewer")).status_code == 200
    assert time.monotonic() - began < 1.0
    assert {r.status_code for r in await asyncio.gather(*waiting)} <= {502, 429}
    asked = len(idp.requests)
    assert (await client.post("/api/login/sso", json={})).status_code in (502, 429)
    assert len(idp.requests) == asked


async def test_a_rotated_key_is_read_once_more(store: Store, idp: FakeIdp) -> None:
    app, client = await _env(store, idp)
    await fakeidp.sign_in(client, idp)
    idp.kid, idp.published = "key-2", ["key-1", "key-2"]
    for known in provider._KNOWN.values():
        known.keys_at -= 2 * provider.KEYS_AGAIN_S
    assert (await fakeidp.sign_in(authutil.new_client(app), idp)).headers["location"] == "/"
    idp.kid = "key-3"  # never published: refused, and the keys are not read at every attempt
    read = idp.requests.count("/jwks")
    landed = await fakeidp.sign_in(authutil.new_client(app), idp)
    assert landed.headers["location"] == "/#/sso/invalid" and idp.requests.count("/jwks") == read


# -- what is refused -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("claims", "header", "code"),
    [
        ({"nonce": "of-another-sign-in"}, {}, "invalid"),
        ({"aud": "another-application"}, {}, "invalid"),
        ({"aud": ["netcorenoc", "other"]}, {}, "invalid"),
        ({"azp": "other"}, {}, "invalid"),
        ({"iss": "https://evil.example"}, {}, "invalid"),
        ({"exp": 1_000_000}, {}, "invalid"),
        ({"iat": 9_999_999_999, "exp": 9_999_999_999}, {}, "invalid"),
        ({"exp": None}, {}, "invalid"),
        ({"sub": None}, {}, "invalid"),
        ({}, {"alg": "none"}, "invalid"),
        ({}, {"alg": "HS256"}, "invalid"),
        ({}, {"crit": ["b64"]}, "invalid"),
        ({}, {"kid": "unknown"}, "invalid"),
        ({"preferred_username": "two words"}, {}, "username"),
        ({"preferred_username": None}, {}, "username"),
        ({"amr": ["pwd"]}, {}, "second-factor"),
        ({"amr": None}, {}, "second-factor"),
        ({"groups": []}, {}, "no-access"),
        ({"groups": None}, {}, "no-access"),
        ({"preferred_username": "adm"}, {}, "conflict"),
        ({"preferred_username": "ADM"}, {}, "conflict"),
        ({"preferred_username": "admin", "groups": ["noc-admins"]}, {}, "conflict"),
    ],
)
async def test_an_answer_that_cannot_be_trusted_opens_nothing(
    store: Store, idp: FakeIdp, claims: dict[str, Any], header: dict[str, Any], code: str
) -> None:
    _app, client = await _env(store, idp)
    users = len(await store.list_users())
    idp.header = header
    landed = await fakeidp.sign_in(client, idp, **claims)
    assert landed.headers["location"] == f"/#/sso/{code}"
    assert auth.COOKIE_NAME not in client.cookies
    assert (await client.get("/api/me")).status_code == 401
    assert len(await store.list_users()) == users
    [row] = [r for r in await _rows(store, "login.fail") if r["details"].get("via") == "sso"]
    assert row["details"]["reason"] == code and row["outcome"] == "denied"


async def test_a_password_account_is_never_taken_over_by_its_name(
    store: Store, idp: FakeIdp
) -> None:
    """Whoever can pick a username at the provider would pick an administrator's."""
    app, client = await _env(store, idp)
    before = await store.get_user_by_name("adm")
    await fakeidp.sign_in(client, idp, preferred_username="adm", groups=["noc-admins"])
    assert await store.get_user_by_name("adm") == before
    assert (await authutil.login(authutil.new_client(app), "admin")).status_code == 200


async def test_the_callback_belongs_to_the_browser_that_began_and_works_once(
    store: Store, idp: FakeIdp
) -> None:
    app, client = await _env(store, idp)
    begun = await client.post("/api/login/sso", json={})
    back = idp.authorize(begun.json()["url"])
    other = authutil.new_client(app)
    assert (await other.get(back)).headers["location"] == "/#/sso/expired"
    # The attempt from elsewhere spent nothing: the person's own browser still signs in — once.
    held = dict(client.cookies)
    assert (await client.get(back)).headers["location"] == "/"
    replay = authutil.new_client(app)
    for name, value in held.items():
        replay.cookies.set(name, value)
    assert (await replay.get(back)).headers["location"] == "/#/sso/expired"


async def test_an_expired_flow_is_not_finished(
    store: Store, idp: FakeIdp, monkeypatch: pytest.MonkeyPatch
) -> None:
    _app, client = await _env(store, idp)
    begun = await client.post("/api/login/sso", json={})
    back = idp.authorize(begun.json()["url"])
    async with store.lock:
        await store.conn.execute("UPDATE sso_flow SET expires_at=?", (time.time() - 1,))
        await store.commit()
    assert (await client.get(back)).headers["location"] == "/#/sso/expired"


async def test_the_answers_issuer_is_checked(store: Store, idp: FakeIdp) -> None:
    """RFC 9207: the mix-up another provider's answer would be."""
    _app, client = await _env(store, idp)
    for swap in ("iss=https%3A%2F%2Fevil.example", ""):
        begun = await client.post("/api/login/sso", json={})
        back = idp.authorize(begun.json()["url"])
        head = back.split("&iss=")[0]
        landed = await client.get(f"{head}&{swap}" if swap else head)
        assert landed.headers["location"] == "/#/sso/invalid"


async def test_the_providers_words_never_reach_the_page(store: Store, idp: FakeIdp) -> None:
    _app, client = await _env(store, idp)
    begun = await client.post("/api/login/sso", json={})
    state = parse_qs(urlsplit(begun.json()["url"]).query)["state"][0]
    landed = await client.get(
        "/api/login/sso/callback",
        params={"state": state, "error": "access_denied", "error_description": "<b>call 555</b>"},
    )
    assert landed.headers["location"] == "/#/sso/refused" and "555" not in landed.text
    [row] = [r for r in await _rows(store, "login.fail") if r["details"].get("via") == "sso"]
    assert "call 555" in row["details"]["detail"]


async def test_the_provider_may_vouch_for_the_second_factor(store: Store, idp: FakeIdp) -> None:
    app, client = await _env(store, idp, second_factor="provider")
    assert (await fakeidp.sign_in(client, idp, amr=None)).headers["location"] == "/"
    [row] = [r for r in await _rows(store, "login.ok") if r["actor"] == "ana"]
    assert row["details"]["second_factor"] == "provider"
    await fakeidp.trust(store, idp, acr="2 3")
    assert (await fakeidp.sign_in(authutil.new_client(app), idp, amr=None, acr="3")).headers[
        "location"
    ] == "/"


async def test_off_is_off(store: Store, idp: FakeIdp) -> None:
    _app, client = await _env(store, idp, enabled=False)
    assert (await client.post("/api/login/sso", json={})).status_code == 409
    assert (await client.get("/api/login/options")).json()["sso"] is None
    assert (await client.post("/api/login/sso/logout", data={})).status_code == 409


async def test_a_provider_that_does_not_answer_is_said_so(
    store: Store, idp: FakeIdp, caplog: pytest.LogCaptureFixture
) -> None:
    _app, client = await _env(store, idp, issuer="https://localhost:1/realms/isp")
    begun = await client.post("/api/login/sso", json={})
    assert begun.status_code == 502 and "is not answering" in begun.json()["detail"]
    assert "did not answer" in caplog.text


async def test_the_certificate_of_the_provider_is_checked(
    store: Store, idp: FakeIdp, caplog: pytest.LogCaptureFixture
) -> None:
    _app, client = await _env(store, idp, ca_pem="")
    begun = await client.post("/api/login/sso", json={})
    assert begun.status_code == 502 and "not trusted here" in caplog.text


# -- a password, for these accounts ----------------------------------------------------------------


async def test_an_account_of_the_providers_has_no_password_to_use(
    store: Store, idp: FakeIdp
) -> None:
    app, client = await _env(store, idp)
    await fakeidp.sign_in(client, idp)
    for guess in ("", auth.NO_PASSWORD, authutil.PW):
        tried = await authutil.sign_in(authutil.new_client(app), "ana", guess)
        assert tried.status_code in (401, 422), (guess, tried.text)
    refused = await client.post(
        "/api/password", json={"old_password": "x" * 12, "new_password": authutil.PW + "!"}
    )
    assert refused.status_code == 409 and "Fake ID" in refused.json()["detail"]


async def test_an_admin_does_not_edit_what_the_groups_give(store: Store, idp: FakeIdp) -> None:
    app, client = await _env(store, idp)
    await fakeidp.sign_in(client, idp)
    user = await store.get_user_by_name("ana")
    assert user is not None
    uid = user["id"]
    admin = await authutil.client_as(app, "admin")
    for path, body in (
        (f"/api/users/{uid}/role", {"role": "viewer"}),
        (f"/api/users/{uid}/password-reset", {}),
        (f"/api/users/{uid}/two-factor/reset", {}),
        (f"/api/users/{uid}/profile", {"display_name": "Ana", "email": "other@isp.example"}),
        ("/api/scope/subject", {"subject": f"user:{uid}", "brokers": [], "customers": []}),
    ):
        answer = await admin.post(path, json=body)
        assert answer.status_code == 409 and "Fake ID" in answer.json()["detail"], (
            path,
            answer.text,
        )
    rows = {r["username"]: r for r in (await admin.get("/api/users")).json()}
    assert rows["ana"]["sso"]["groups"] == ["noc-operators"] and not rows["ana"]["scopable"]
    assert rows["edt"]["sso"] is None


# -- signing out at the provider ------------------------------------------------------------------


async def test_signing_out_at_the_provider_signs_out_here(store: Store, idp: FakeIdp) -> None:
    app, client = await _env(store, idp)
    await fakeidp.sign_in(client, idp)
    other = authutil.new_client(app)
    await fakeidp.sign_in(other, idp, sid="provider-session-2")
    provider = authutil.new_client(app)

    async def tell(token: str) -> int:
        answer = await provider.post("/api/login/sso/logout", data={"logout_token": token})
        return answer.status_code

    # An ID token — which has a nonce, and no event — signs nobody out.
    claims = {"iss": idp.issuer, "aud": fakeidp.CLIENT_ID, "iat": time.time(), "sub": "ana-0001"}
    assert await tell(idp.sign({**claims, "nonce": "n"})) == 400
    assert await tell(idp.logout_token(sub="ana-0001", iat=time.time() - 3600)) == 400
    assert (await client.get("/api/me")).status_code == 200

    assert await tell(idp.logout_token(sub="ana-0001", sid="provider-session-1")) == 200
    assert (await client.get("/api/me")).status_code == 401
    assert (await other.get("/api/me")).status_code == 200
    assert await tell(idp.logout_token(sub="ana-0001")) == 200
    assert (await other.get("/api/me")).status_code == 401


# -- confirming an act at the provider (ADR #573) --------------------------------------------------


async def _confirm(client: httpx.AsyncClient, idp: FakeIdp, **claims: Any) -> tuple[str, Any]:
    begun = await client.post("/api/me/sso/confirm")
    assert begun.status_code == 200, begun.text
    handle = begun.json()["flow"]
    waiting = await client.post("/api/me/sso/flow", json={"flow": handle})
    assert waiting.json() == {"status": "waiting"}
    landed = await client.get(idp.authorize(begun.json()["url"], **claims))
    assert landed.headers["location"] == "/sso-done.html"
    return handle, (await client.post("/api/me/sso/flow", json={"flow": handle})).json()


async def _admin(app: Any, idp: FakeIdp) -> httpx.AsyncClient:
    client = authutil.new_client(app)
    idp.claims = {"groups": ["noc-admins"]}
    assert (await fakeidp.sign_in(client, idp)).headers["location"] == "/"
    return client


async def _target(store: Store) -> int:
    user = await store.get_user_by_name("vwr")
    assert user is not None
    return int(user["id"])


async def test_an_act_is_confirmed_at_the_provider_once(store: Store, idp: FakeIdp) -> None:
    app, _ = await _env(store, idp)
    client, uid = await _admin(app, idp), await _target(store)
    path = f"/api/users/{uid}/delete"
    refused = await client.post(path, json=authutil.STEP_UP)
    assert refused.status_code == 403  # someone else's password is not this person's confirmation

    handle, outcome = await _confirm(client, idp)
    assert outcome == {"status": "ok", "second_factor": "amr:otp"}
    assert idp.asked[-1]["prompt"] == "login"
    done = await client.post(path, json={"stepup": {"sso": handle}})
    assert done.status_code == 200, done.text
    editor = await store.get_user_by_name("edt")
    assert editor is not None
    again = await client.post(f"/api/users/{editor['id']}/delete", json={"stepup": {"sso": handle}})
    assert again.status_code == 403
    [row] = [r for r in await _rows(store, "user.delete") if r["outcome"] == "ok"]
    assert row["actor"] == "ana" and "amr:otp" in str(row["details"])


@pytest.mark.parametrize(
    ("claims", "code"),
    [
        ({"sub": "bia-0002"}, "mismatch"),
        ({"auth_time": 1_700_000_000}, "not-fresh"),
        ({"auth_time": None}, "not-fresh"),
        ({"amr": ["pwd"]}, "second-factor"),
        ({"nonce": "x"}, "invalid"),
    ],
)
async def test_a_confirmation_that_shows_nothing_new_confirms_nothing(
    store: Store, idp: FakeIdp, claims: dict[str, Any], code: str
) -> None:
    app, _ = await _env(store, idp)
    client, uid = await _admin(app, idp), await _target(store)
    handle, outcome = await _confirm(client, idp, **claims)
    assert (outcome["status"], outcome["code"]) == ("refused", code)
    done = await client.post(f"/api/users/{uid}/delete", json={"stepup": {"sso": handle}})
    assert done.status_code == 403
    assert await store.get_user(uid) is not None


async def test_a_confirmation_is_the_sessions_that_asked(store: Store, idp: FakeIdp) -> None:
    app, _ = await _env(store, idp)
    client, other = await _admin(app, idp), await _admin(app, idp)
    handle, _outcome = await _confirm(client, idp)
    assert (await other.post("/api/me/sso/flow", json={"flow": handle})).status_code == 404
    path = f"/api/users/{await _target(store)}/delete"
    assert (await other.post(path, json={"stepup": {"sso": handle}})).status_code == 403


async def test_a_password_account_confirms_with_its_password(store: Store, idp: FakeIdp) -> None:
    app, _ = await _env(store, idp)
    admin = await authutil.client_as(app, "admin")
    assert (await admin.post("/api/me/sso/confirm")).status_code == 409
    path = f"/api/users/{await _target(store)}/delete"
    both = {**authutil.STEP_UP["stepup"], "sso": "h" * 40}
    assert (await admin.post(path, json={"stepup": both})).status_code == 422
    assert (await admin.post(path, json={"stepup": {}})).status_code == 422
    assert (await admin.post(path, json={"stepup": {"sso": "h" * 40}})).status_code == 403
    assert (await admin.post(path, json=authutil.STEP_UP)).status_code == 200

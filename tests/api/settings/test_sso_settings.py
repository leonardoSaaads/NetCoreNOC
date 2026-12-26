"""The identity provider's settings (ADRs #570-#574): tested before it is on, its secret write-only,
and what a save does to people."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from netcorenoc.crosscutting.identity import auth
from netcorenoc.crosscutting.sso.config import META_KEY
from netcorenoc.store import Store

import authutil
import fakeidp
from fakeidp import FakeIdp


@pytest.fixture
def idp() -> Any:
    with FakeIdp() as server:
        yield server


def _form(idp: FakeIdp, **fields: Any) -> dict[str, Any]:
    return {
        "enabled": True,
        "name": "Fake ID",
        "issuer": idp.issuer,
        "client_id": fakeidp.CLIENT_ID,
        "client_secret": fakeidp.CLIENT_SECRET,
        "ca_pem": idp.ca_pem,
        "public_url": fakeidp.PUBLIC_URL,
        "rules": [
            {"group": "noc-admins", "role": "admin"},
            {"group": "noc-operators", "role": "editor"},
        ],
        **fields,
    }


async def _env(store: Store) -> tuple[Any, httpx.AsyncClient]:
    _engine, _queue, app = await authutil.make_env(store)
    return app, await authutil.client_as(app, "admin")


async def _test(
    client: httpx.AsyncClient, idp: FakeIdp, form: dict[str, Any], **claims: Any
) -> Any:
    """Test a draft: ``(the handle, how it ended)``."""
    begun = await client.post("/api/sso/test", json=form)
    assert begun.status_code == 200, begun.text
    landed = await client.get(idp.authorize(begun.json()["url"], **claims))
    assert landed.headers["location"] == "/sso-done.html"
    handle = begun.json()["flow"]
    return handle, (await client.post("/api/me/sso/flow", json={"flow": handle})).json()


async def _save(client: httpx.AsyncClient, form: dict[str, Any], **more: Any) -> httpx.Response:
    return await client.post("/api/sso", json={**form, **authutil.STEP_UP, **more})


async def _on(client: httpx.AsyncClient, idp: FakeIdp, **fields: Any) -> dict[str, Any]:
    """Test a configuration and switch it on."""
    form = _form(idp, **fields)
    handle, _outcome = await _test(client, idp, form)
    saved = await _save(client, form, tested=handle)
    assert saved.status_code == 200, saved.text
    return form


async def test_nothing_untested_is_switched_on(store: Store, idp: FakeIdp) -> None:
    app, admin = await _env(store)
    form = _form(idp)
    refused = await _save(admin, form)
    assert refused.status_code == 409 and "test the sign-in" in refused.json()["detail"]
    assert (await _save(admin, {**form, "enabled": False})).status_code == 200  # a draft is kept

    handle, outcome = await _test(admin, idp, form)
    said = outcome["said"]
    assert outcome["status"] == "ok" and said["username"] == "ana" and said["role"] == "editor"
    assert said["second_factor"] == "amr:otp" and said["confirms"] is True
    # The test signed nobody in: no account, and the admin is still who they were.
    assert await store.get_user_by_name("ana") is None
    assert (await admin.get("/api/me")).json()["user"] == "adm"

    # What a test proved is what may be switched on, field by field.
    for changed in ({"groups_claim": "roles"}, {"client_secret": "other"}, {"acr": "2"}):
        assert (await _save(admin, {**form, **changed}, tested=handle)).status_code == 409, changed
    saved = await _save(admin, form, tested=handle)
    assert saved.status_code == 200 and saved.json()["enabled"] and saved.json()["tested"]
    # The groups and the name are not the connection: they change without another test.
    assert (await _save(admin, {**form, "name": "ISP account"})).status_code == 200
    options = await authutil.new_client(app).get("/api/login/options")
    assert options.json()["sso"] == {"name": "ISP account", "passwords": "everyone"}


async def test_a_failed_test_says_why_and_proves_nothing(store: Store, idp: FakeIdp) -> None:
    _app, admin = await _env(store)
    form = _form(idp)
    handle, outcome = await _test(admin, idp, form, nonce="x")
    assert (outcome["status"], outcome["code"]) == ("refused", "invalid") and outcome["detail"]
    assert (await _save(admin, form, tested=handle)).status_code == 409


async def test_a_test_is_its_admins_and_its_sessions(store: Store, idp: FakeIdp) -> None:
    app, admin = await _env(store)
    form = _form(idp)
    handle, _outcome = await _test(admin, idp, form)
    other = await authutil.client_as(app, "admin")
    assert (await _save(other, form, tested=handle)).status_code == 409


async def test_the_secret_is_never_shown_and_goes_only_where_it_was_given_for(
    store: Store, idp: FakeIdp
) -> None:
    _app, admin = await _env(store)
    await _on(admin, idp)
    shown = (await admin.get("/api/sso")).json()
    assert fakeidp.CLIENT_SECRET not in json.dumps(shown) and shown["client_secret_set"]
    raw = await store.conn.execute("SELECT value FROM meta WHERE key=?", (META_KEY,))
    row = await raw.fetchone()
    assert row is not None and "cret" not in str(row[0])

    kept = _form(idp)
    del kept["client_secret"]
    assert (await _save(admin, kept)).status_code == 200
    # A borrowed session must not have the appliance hand the secret to a server of its choosing.
    elsewhere = {**kept, "issuer": "https://evil.example"}
    refused = await admin.post("/api/sso/test", json=elsewhere)
    assert refused.status_code == 400 and "client secret is missing" in refused.json()["detail"]


async def test_changing_it_takes_a_step_up(store: Store, idp: FakeIdp) -> None:
    app, admin = await _env(store)
    assert (await admin.post("/api/sso", json=_form(idp))).status_code == 422
    wrong = {"stepup": {**authutil.STEP_UP["stepup"], "password": "wrong wrong wrong"}}
    form = {**_form(idp), "enabled": False}
    assert (await admin.post("/api/sso", json={**form, **wrong})).status_code == 403
    assert (await admin.post("/api/sso/scim-token", json=wrong)).status_code == 403
    for role in ("viewer", "editor"):
        client = await authutil.client_as(app, role)
        assert (await client.get("/api/sso")).status_code == 403
        assert (await client.post("/api/sso", json={**form, **authutil.STEP_UP})).status_code == 403


@pytest.mark.parametrize(
    ("fields", "says"),
    [
        ({"issuer": "http://id.example"}, "https address"),
        ({"public_url": "http://noc.example"}, "must be https"),
        ({"client_id": ""}, "client ID"),
        ({"name": ""}, "give the provider a name"),
        ({"rules": []}, "nobody could sign in"),
        ({"rules": [{"group": "a", "role": "admin"}, {"group": "a", "role": "viewer"}]}, "once"),
        ({"rules": [{"group": "a", "role": "viewer", "brokers": [77]}]}, "no such broker: [77]"),
        ({"rules": [{"group": "a", "role": "viewer", "customers": [9]}]}, "no such customer: [9]"),
        ({"username_claim": ""}, "name the claims"),
    ],
)
async def test_what_cannot_work_is_said(
    store: Store, idp: FakeIdp, fields: dict[str, Any], says: str
) -> None:
    _app, admin = await _env(store)
    for answer in (
        await _save(admin, _form(idp, **fields)),
        await admin.post("/api/sso/test", json=_form(idp, **fields)),
    ):
        assert answer.status_code == 400 and says in answer.json()["detail"], answer.text


# -- what a save does to people --------------------------------------------------------------------


async def test_a_changed_rule_moves_everyone_it_names(store: Store, idp: FakeIdp) -> None:
    app, admin = await _env(store)
    form = await _on(admin, idp)
    person = authutil.new_client(app)
    await fakeidp.sign_in(person, idp)
    saved = await _save(admin, {**form, "rules": [{"group": "noc-operators", "role": "viewer"}]})
    assert saved.json()["people_moved"] == {"changed": ["ana"], "lost": []}
    assert (await person.get("/api/me")).status_code == 401
    saved = await _save(admin, {**form, "rules": [{"group": "noc-admins", "role": "admin"}]})
    assert saved.json()["people_moved"] == {"changed": [], "lost": ["ana"]}
    assert saved.json()["without_access"] == 1
    assert saved.json()["seen_groups"] == ["noc-operators"]


async def test_an_admin_does_not_lock_themself_out(store: Store, idp: FakeIdp) -> None:
    app, admin = await _env(store)
    form = await _on(admin, idp)
    ana = authutil.new_client(app)
    idp.claims = {"groups": ["noc-admins"]}
    await fakeidp.sign_in(ana, idp)
    begun = (await ana.post("/api/me/sso/confirm")).json()
    await ana.get(idp.authorize(begun["url"]))
    body = {**form, "rules": [{"group": "noc-operators", "role": "admin"}]}
    refused = await ana.post("/api/sso", json={**body, "stepup": {"sso": begun["flow"]}})
    assert refused.status_code == 409 and "your own admin access" in refused.json()["detail"]
    assert (await ana.get("/api/me")).json()["role"] == "admin"
    assert (await admin.get("/api/sso")).json()["rules"][0]["group"] == "noc-admins"


async def test_switching_it_off_ends_its_sessions(store: Store, idp: FakeIdp) -> None:
    app, admin = await _env(store)
    form = await _on(admin, idp)
    person = authutil.new_client(app)
    await fakeidp.sign_in(person, idp)
    assert (await _save(admin, {**form, "enabled": False})).status_code == 200
    assert (await person.get("/api/me")).status_code == 401
    assert (await admin.get("/api/me")).status_code == 200


async def test_another_issuer_starts_over_with_who_is_who(store: Store, idp: FakeIdp) -> None:
    """A subject is one provider's: the new one's `ana-0001` may be somebody else."""
    app, admin = await _env(store)
    await _on(admin, idp)
    await fakeidp.sign_in(authutil.new_client(app), idp)
    with FakeIdp() as new:
        await _on(admin, new)
        user = await store.get_user_by_name("ana")
        assert user is not None
        person = await store.sso_person(int(user["id"]))
        assert person is not None and person["subject"] is None
        landed = await fakeidp.sign_in(
            authutil.new_client(app), new, preferred_username="bia", sub="ana-0001"
        )
        assert landed.headers["location"] == "/"
        assert await store.get_user_by_name("ana") is not None
        assert await store.get_user_by_name("bia") is not None


# -- the provisioning token ------------------------------------------------------------------------


async def test_the_provisioning_token_is_shown_once_and_replaced(
    store: Store, idp: FakeIdp
) -> None:
    app, admin = await _env(store)
    assert (await admin.post("/api/sso/scim-token", json=authutil.STEP_UP)).status_code == 409
    await _on(admin, idp)
    first = (await admin.post("/api/sso/scim-token", json=authutil.STEP_UP)).json()["token"]
    second = (await admin.post("/api/sso/scim-token", json=authutil.STEP_UP)).json()["token"]
    assert first.startswith("ncscim_") and first != second
    shown = (await admin.get("/api/sso")).json()
    assert shown["scim"]["token_set"] and second not in json.dumps(shown)
    assert shown["paths"]["scim"] == "/api/scim/v2"

    async def opens(token: str) -> int:
        client = authutil.new_client(app)
        headers = {"Authorization": f"Bearer {token}"}
        return (await client.get("/api/scim/v2/Users", headers=headers)).status_code

    assert (await opens(first), await opens(second)) == (401, 200)
    assert (await admin.request("DELETE", "/api/sso/scim-token")).status_code == 200
    assert await opens(second) == 401


# -- how one account signs in ----------------------------------------------------------------------


async def _uid(store: Store, name: str) -> int:
    user = await store.get_user_by_name(name)
    assert user is not None
    return int(user["id"])


async def test_an_account_is_moved_to_the_provider_and_back(store: Store, idp: FakeIdp) -> None:
    app, admin = await _env(store)
    uid = await _uid(store, "edt")
    path = f"/api/users/{uid}/sign-in"
    move = {"through": "provider", "username": "ana", **authutil.STEP_UP}
    assert (await admin.post(path, json=move)).status_code == 409  # nothing to move it to
    await _on(admin, idp)
    editor = await authutil.client_as(app, "editor")
    moved = await admin.post(path, json=move)
    assert moved.json() == {"through": "provider", "username": "ana"}, moved.text
    assert (await editor.get("/api/me")).status_code == 401
    assert (await authutil.sign_in(authutil.new_client(app), "ana")).status_code == 401
    person = authutil.new_client(app)
    assert (await fakeidp.sign_in(person, idp)).headers["location"] == "/"
    assert await _uid(store, "ana") == uid  # the same account, with everything it owns

    back = await admin.post(path, json={"through": "password", **authutil.STEP_UP})
    temporary = back.json()["temporary_password"]
    assert (await person.get("/api/me")).status_code == 401
    first = await authutil.new_client(app).post(
        "/api/login", json={"username": "ana", "password": temporary}
    )
    assert first.json()["must_change_password"] is True
    assert (await admin.post(path, json={"through": "password", **authutil.STEP_UP})).json()[
        "detail"
    ] == "this account already signs in so"


async def test_who_is_never_moved(store: Store, idp: FakeIdp) -> None:
    app, admin = await _env(store)
    await _on(admin, idp)

    async def move(name: str, client: httpx.AsyncClient, **more: Any) -> httpx.Response:
        body = {"through": "provider", **authutil.STEP_UP, **more}
        return await client.post(f"/api/users/{await _uid(store, name)}/sign-in", json=body)

    async with store.lock:
        await store.conn.execute("UPDATE app_user SET is_owner=false")
        await store.conn.execute("UPDATE app_user SET is_owner=true WHERE username='admin'")
        await store.commit()
    owner = await move("admin", admin)
    assert owner.status_code == 400 and "super admin" in owner.json()["detail"]
    assert (await move("adm", admin)).status_code == 400  # not one's own
    assert (await move("vwr", admin, username="EDT")).status_code == 409  # another's name
    assert (await move("vwr", admin, username="two words")).status_code == 400
    editor = await authutil.client_as(app, "editor")
    assert (await move("vwr", editor)).status_code == 403
    assert await store.sso_people() == []


async def test_the_database_itself_keeps_the_super_admin_out(store: Store) -> None:
    await authutil.make_env(store)
    async with store.lock:
        await store.conn.execute("UPDATE app_user SET is_owner=true WHERE username='admin'")
        await store.commit()
        with pytest.raises(Exception, match="never through a provider"):
            await store.tie_to_provider(await _uid(store, "admin"), "admin", 0.0)
        await store.rollback()


def test_the_password_marker_verifies_nothing() -> None:
    for guess in ("", auth.NO_PASSWORD, "x"):
        assert not auth.verify_password(guess, auth.NO_PASSWORD)

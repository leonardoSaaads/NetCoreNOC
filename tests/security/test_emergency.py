"""Emergency access (ADR #574): the super admin's password, for the day the provider is down."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import httpx
import pytest

from netcorenoc.crosscutting.mailing import mail
from netcorenoc.engine.operate import breakglass
from netcorenoc.store import Store

import authutil
import fakeidp
from fakeidp import FakeIdp
from fakesmtp import FakeSmtp


@pytest.fixture
def idp() -> Any:
    with FakeIdp() as server:
        yield server


async def _env(store: Store, *, owner: str = "adm") -> tuple[Any, httpx.AsyncClient]:
    _engine, _queue, app = await authutil.make_env(store)
    async with store.lock:
        await store.conn.execute("UPDATE app_user SET is_owner=false")
        await store.conn.execute("UPDATE app_user SET is_owner=true WHERE username=?", (owner,))
        await store.commit()
    return app, await authutil.client_as(app, "admin")


async def _save(client: httpx.AsyncClient, idp: FakeIdp, **fields: Any) -> httpx.Response:
    form = {
        "enabled": True,
        "name": "Fake ID",
        "issuer": idp.issuer,
        "client_id": fakeidp.CLIENT_ID,
        "ca_pem": idp.ca_pem,
        "public_url": fakeidp.PUBLIC_URL,
        "rules": [{"group": r.group, "role": r.role} for r in fakeidp.RULES],
        **fields,
        **authutil.STEP_UP,
    }
    return await client.post("/api/sso", json=form)


async def _actions(store: Store, *names: str) -> list[dict[str, Any]]:
    return [r for r in await store.audit_all() if r["action"] in names]


async def test_only_the_super_admin_uses_a_password(store: Store, idp: FakeIdp) -> None:
    app, owner = await _env(store)
    await fakeidp.trust(store, idp)
    editor = await authutil.client_as(app, "editor")
    saved = await _save(owner, idp, passwords="emergency")
    assert saved.status_code == 200, saved.text
    # Every other password's session ends with the change; the super admin's does not.
    assert (await editor.get("/api/me")).status_code == 401
    assert (await owner.get("/api/me")).status_code == 200
    options = (await authutil.new_client(app).get("/api/login/options")).json()
    assert options["sso"] == {"name": "Fake ID", "passwords": "emergency"}

    right = await authutil.sign_in(authutil.new_client(app), "edt")
    assert (
        right.status_code == 403 and "sign in through your organization" in right.json()["detail"]
    )
    # A wrong password hears what it always heard: nothing about the account or the mode.
    wrong = await authutil.sign_in(authutil.new_client(app), "edt", "wrong wrong wrong")
    nobody = await authutil.sign_in(authutil.new_client(app), "nobody", "wrong wrong wrong")
    assert (wrong.status_code, wrong.json()) == (nobody.status_code, nobody.json())
    assert wrong.status_code == 401

    inside = authutil.new_client(app)
    assert (await authutil.login(inside, "admin")).status_code == 200
    [row] = await _actions(store, "login.emergency")
    assert row["actor"] == "adm" and row["outcome"] == "ok"


async def test_a_sign_in_half_way_does_not_slip_through(store: Store, idp: FakeIdp) -> None:
    app, owner = await _env(store)
    await fakeidp.trust(store, idp)
    client = authutil.new_client(app)
    first = await client.post("/api/login", json={"username": "edt", "password": authutil.PW})
    challenge = first.json()["challenge"]
    assert (await _save(owner, idp, passwords="emergency")).status_code == 200
    code = {"challenge": challenge, "code": authutil.code()}
    assert (await client.post("/api/login/code", json=code)).status_code == 410


async def test_it_is_not_chosen_before_the_super_admin_could_get_in(
    store: Store, idp: FakeIdp
) -> None:
    """The bootstrap super admin has a password to change and no authenticator."""
    _app, admin = await _env(store, owner="admin")
    await fakeidp.trust(store, idp)
    refused = await _save(admin, idp, passwords="emergency")
    assert refused.status_code == 409 and "set up an authenticator" in refused.json()["detail"]
    assert (await admin.get("/api/me")).status_code == 200


async def test_off_or_unreadable_is_never_a_lock_out(store: Store, idp: FakeIdp) -> None:
    app, _owner = await _env(store)
    await fakeidp.trust(store, idp, passwords="emergency", enabled=False)
    assert (await authutil.login(authutil.new_client(app), "editor")).status_code == 200
    async with store.lock:
        await store.set_meta("config.sso", "{not json")
        await store.commit()
    assert (await authutil.login(authutil.new_client(app), "editor")).status_code == 200


async def test_an_account_is_not_given_a_password_nobody_may_use(
    store: Store, idp: FakeIdp
) -> None:
    app, owner = await _env(store)
    await fakeidp.trust(store, idp, passwords="emergency")
    await fakeidp.sign_in(authutil.new_client(app), idp)
    user = await store.get_user_by_name("ana")
    assert user is not None
    body = {"through": "password", **authutil.STEP_UP}
    refused = await owner.post(f"/api/users/{user['id']}/sign-in", json=body)
    assert refused.status_code == 409 and "only the super admin" in refused.json()["detail"]


async def test_every_administrator_is_told(store: Store, idp: FakeIdp) -> None:
    app, _owner = await _env(store)
    await fakeidp.trust(store, idp, passwords="emergency")
    with FakeSmtp("noc@isp.example", "secret") as server:
        config = mail.MailConfig(
            enabled=True,
            host="127.0.0.1",
            port=server.port,
            security="none",
            username="noc@isp.example",
            password="secret",
            sender="noc@isp.example",
        )
        async with store.lock:
            await store.set_meta(mail.META_KEY, mail.to_document(config))
            for name, address in (("adm", "adm@isp.example"), ("edt", "edt@isp.example")):
                user = await store.get_user_by_name(name)
                assert user is not None
                await store.set_user_email(int(user["id"]), address, 0.0)
            await store.commit()
        assert (await authutil.login(authutil.new_client(app), "admin")).status_code == 200
        for _ in range(100):
            if server.messages:
                break
            await asyncio.sleep(0.05)
    [message] = server.messages  # the admin; the editor is not told
    assert message["To"] == "adm@isp.example" and "emergency" in message["Subject"]
    assert "'adm'" in str(message.get_payload(decode=True))


async def test_the_bell_says_it_for_a_day(store: Store, idp: FakeIdp) -> None:
    app, _owner = await _env(store)
    async with store.reading():
        assert breakglass.check_access(await breakglass.read(store), time.time()) == []
    await fakeidp.trust(store, idp, passwords="emergency")

    async def state(at: float) -> tuple[str, str]:
        async with store.reading():
            [check] = breakglass.check_access(await breakglass.read(store), at)
        return check["state"], check["detail"]

    now = time.time()
    assert await state(now) == ("ok", "adm can sign in with a password and a code; never used.")
    await authutil.login(authutil.new_client(app), "admin")
    assert (await state(now + 60))[0] == "warn"
    assert (await state(now + 90_000))[0] == "ok"
    async with store.lock:
        await store.conn.execute("DELETE FROM user_second_factor")
        await store.commit()
    used, detail = await state(now + 90_000)
    assert used == "warn" and "Nobody could get in" in detail


async def test_outside_the_mode_a_password_is_an_ordinary_sign_in(store: Store) -> None:
    await _env(store)
    assert await _actions(store, "login.emergency") == []
    assert json.loads((await _actions(store, "login.ok"))[0]["details"]) is not None

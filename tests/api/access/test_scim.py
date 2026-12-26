"""SCIM 2.0 (ADR #572): what Microsoft Entra ID and Okta send, and what they may not do."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

import httpx
import pytest

from netcorenoc.api.access import scim as door
from netcorenoc.crosscutting.identity import auth
from netcorenoc.crosscutting.sso import scim
from netcorenoc.crosscutting.sso.rules import GroupRule
from netcorenoc.store import Store

import authutil
import fakeidp
from fakeidp import FakeIdp

TOKEN = "ncscim_" + "t" * 43
BASE = "/api/scim/v2"
URL = fakeidp.PUBLIC_URL + BASE


@pytest.fixture
def idp() -> Any:
    with FakeIdp() as server:
        yield server


async def _env(store: Store, idp: FakeIdp, **fields: Any) -> tuple[Any, httpx.AsyncClient]:
    """An appliance that trusts the provider, and the provider's provisioning client."""
    _engine, _queue, app = await authutil.make_env(store)
    config = await fakeidp.trust(store, idp, **fields)
    async with store.lock:
        await store.set_sso_config(replace(config, scim_hash=auth.hash_token(TOKEN)))
        await store.commit()
    client = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),  # type: ignore[arg-type]
        base_url=authutil.ORIGIN,
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/scim+json"},
    )
    return app, client


def _person(name: str, **more: Any) -> dict[str, Any]:
    return {
        "schemas": [scim.USER],
        "userName": name,
        "externalId": f"ext-{name}",
        "displayName": name.title(),
        "emails": [{"value": f"{name}@isp.example", "type": "work", "primary": True}],
        "active": True,
        **more,
    }


async def _create(client: httpx.AsyncClient, name: str, **more: Any) -> str:
    made = await client.post(f"{BASE}/Users", json=_person(name, **more))
    assert made.status_code == 201, made.text
    return str(made.json()["id"])


async def _group(client: httpx.AsyncClient, name: str, *members: str) -> str:
    body = {"displayName": name, "members": [{"value": m} for m in members]}
    made = await client.post(f"{BASE}/Groups", json=body)
    assert made.status_code == 201, made.text
    return str(made.json()["id"])


def _patch(*operations: dict[str, Any]) -> dict[str, Any]:
    return {
        "schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"],
        "Operations": list(operations),
    }


async def _access(store: Store, name: str) -> tuple[str, bool]:
    user = await store.get_user_by_name(name)
    assert user is not None, name
    return str(user["role"]), bool(user["disabled"])


# -- the door --------------------------------------------------------------------------------------


async def test_only_its_own_token_opens_it_and_it_opens_nothing_else(
    store: Store, idp: FakeIdp
) -> None:
    app, client = await _env(store, idp)
    service = await authutil.make_token(store, "svc", "admin")
    for given in ("", "Bearer ", f"Bearer {service}", f"Basic {TOKEN}", f"Bearer {TOKEN}x"):
        answer = await client.get(f"{BASE}/Users", headers={"Authorization": given})
        assert answer.status_code == 401, given
        assert answer.headers["content-type"] == door.MEDIA_TYPE
        assert answer.headers["www-authenticate"] == "Bearer"
        assert answer.json()["status"] == "401"
    assert (await client.get("/api/users")).status_code == 401
    admin = await authutil.client_as(app, "admin")
    assert (await admin.get(f"{BASE}/Users")).status_code == 401


async def test_guessing_is_stopped_early(store: Store, idp: FakeIdp) -> None:
    _app, client = await _env(store, idp)
    codes = [
        (await client.get(f"{BASE}/Users", headers={"Authorization": f"Bearer {n}"})).status_code
        for n in range(12)
    ]
    assert codes == [401] * 10 + [429] * 2


async def test_with_no_token_made_nothing_opens_it(store: Store, idp: FakeIdp) -> None:
    _app, client = await _env(store, idp)
    await fakeidp.trust(store, idp)
    for given in ("", "Bearer ", "Bearer x"):
        answer = await client.get(f"{BASE}/Users", headers={"Authorization": given})
        assert answer.status_code == 401


async def test_what_it_says_about_itself(store: Store, idp: FakeIdp) -> None:
    _app, client = await _env(store, idp)
    service = (await client.get(f"{BASE}/ServiceProviderConfig")).json()
    assert service["patch"]["supported"] and not service["bulk"]["supported"]
    kinds = (await client.get(f"{BASE}/ResourceTypes")).json()
    assert [k["endpoint"] for k in kinds["Resources"]] == ["/Users", "/Groups"]
    schemas = (await client.get(f"{BASE}/Schemas")).json()
    assert [s["id"] for s in schemas["Resources"]] == [scim.USER, scim.GROUP]


# -- a person's life, as Entra ID tells it ---------------------------------------------------------


async def test_a_person_is_provisioned_signs_in_and_leaves(store: Store, idp: FakeIdp) -> None:
    app, client = await _env(store, idp)
    found = await client.get(f"{BASE}/Users", params={"filter": 'userName eq "ana"'})
    assert found.json()["totalResults"] == 0 and found.json()["Resources"] == []

    made = await client.post(f"{BASE}/Users", json=_person("ana"))
    assert made.status_code == 201 and made.headers["content-type"] == door.MEDIA_TYPE
    body = made.json()
    assert made.headers["location"] == body["meta"]["location"] == f"{URL}/Users/{body['id']}"
    assert (body["userName"], body["externalId"], body["active"]) == ("ana", "ext-ana", True)
    assert body["emails"][0]["value"] == "ana@isp.example"
    # No group yet, so no access: an account is a name until a group gives it something to do.
    assert await _access(store, "ana") == ("viewer", True)

    gid = await _group(client, "noc-operators")
    added = await client.patch(
        f"{BASE}/Groups/{gid}",
        json=_patch({"op": "Add", "path": "members", "value": [{"value": body["id"]}]}),
    )
    assert added.status_code == 204 and added.content == b""
    assert await _access(store, "ana") == ("editor", False)

    browser = authutil.new_client(app)
    # The pushed group is the one that counts: the token's claim to be an admin is not.
    landed = await fakeidp.sign_in(browser, idp, groups=["noc-operators"])
    assert landed.headers["location"] == "/"
    assert (await browser.get("/api/me")).json()["role"] == "editor"

    left = await client.patch(
        f"{BASE}/Users/{body['id']}",
        json=_patch({"op": "Replace", "path": "active", "value": "False"}),
    )
    assert left.status_code == 200 and left.json()["active"] is False
    assert (await browser.get("/api/me")).status_code == 401
    landed = await fakeidp.sign_in(authutil.new_client(app), idp)
    assert landed.headers["location"] == "/#/sso/disabled"

    gone = await client.delete(f"{BASE}/Users/{body['id']}")
    assert gone.status_code == 204 and await store.get_user_by_name("ana") is None
    assert (await client.get(f"{BASE}/Users/{body['id']}")).status_code == 404


async def test_okta_deactivates_without_a_path(store: Store, idp: FakeIdp) -> None:
    _app, client = await _env(store, idp)
    uid = await _create(client, "ana")
    await _group(client, "noc-viewers", uid)
    assert await _access(store, "ana") == ("viewer", False)
    await client.patch(
        f"{BASE}/Users/{uid}", json=_patch({"op": "replace", "value": {"active": False}})
    )
    assert await _access(store, "ana") == ("viewer", True)
    # And back, with a whole PUT.
    await client.put(f"{BASE}/Users/{uid}", json=_person("ana"))
    assert await _access(store, "ana") == ("viewer", False)


async def test_a_groups_members_come_and_go_every_way_it_is_said(
    store: Store, idp: FakeIdp
) -> None:
    _app, client = await _env(store, idp)
    ana, bia, caio = [await _create(client, n) for n in ("ana", "bia", "caio")]
    gid = await _group(client, "noc-admins", ana, bia, caio)

    async def left(*operations: dict[str, Any]) -> list[str]:
        answer = await client.patch(f"{BASE}/Groups/{gid}", json=_patch(*operations))
        assert answer.status_code == 204, answer.text
        members = (await client.get(f"{BASE}/Groups/{gid}")).json()["members"]
        return [m["display"] for m in members]

    assert await left({"op": "remove", "path": f'members[value eq "{ana}"]'}) == ["bia", "caio"]
    assert await _access(store, "ana") == ("admin", True)
    assert await left({"op": "Remove", "path": "members", "value": [{"value": bia}]}) == ["caio"]
    assert await left(
        {"op": "remove", "path": "members", "value": [{"value": caio}]},
        {"op": "add", "path": "members", "value": [{"value": ana}, {"value": bia}]},
    ) == ["ana", "bia"]
    assert await left({"op": "replace", "value": {"members": [{"value": caio}]}}) == ["caio"]
    assert await left({"op": "remove", "path": "members"}) == []
    assert await _access(store, "caio") == ("admin", True)


async def test_a_member_it_does_not_have_does_not_stop_the_others(
    store: Store, idp: FakeIdp
) -> None:
    _app, client = await _env(store, idp)
    ana = await _create(client, "ana")
    local = await store.get_user_by_name("adm")
    assert local is not None
    gid = await _group(client, "noc-viewers", ana, "999999", str(local["id"]), "not-an-id")
    members = (await client.get(f"{BASE}/Groups/{gid}")).json()["members"]
    assert [m["value"] for m in members] == [ana]
    assert await store.get_user_by_name("adm") == local
    rows = [r for r in await store.audit_all() if r["action"] == "sso.group"]
    assert json.loads(rows[-1]["details"])["unknown"] == 2 and rows[-1]["actor"] == "scim"


# -- what the groups give --------------------------------------------------------------------------


async def test_a_group_taken_away_takes_what_it_gave(store: Store, idp: FakeIdp) -> None:
    app, client = await _env(store, idp)
    # Signed in before the provider pushed anything: the claim gives the access.
    await fakeidp.sign_in(authutil.new_client(app), idp)
    ana = await store.get_user_by_name("ana")
    assert ana is not None and await _access(store, "ana") == ("editor", False)
    # Pushed empty, the group says nothing yet; with someone else in it, it says ana is not.
    gid = await _group(client, "noc-operators")
    assert await _access(store, "ana") == ("editor", False)
    bia = await _create(client, "bia")
    add = {"op": "add", "path": "members", "value": [{"value": bia}]}
    await client.patch(f"{BASE}/Groups/{gid}", json=_patch(add))
    assert await _access(store, "ana") == ("editor", True)
    add["value"] = [{"value": str(ana["id"])}]
    await client.patch(f"{BASE}/Groups/{gid}", json=_patch(add))
    assert await _access(store, "ana") == ("editor", False)
    # The group goes, and no older claim gives its access back.
    assert (await client.delete(f"{BASE}/Groups/{gid}")).status_code == 204
    assert await _access(store, "ana") == ("editor", True)


async def test_a_renamed_group_is_matched_by_its_new_name(store: Store, idp: FakeIdp) -> None:
    _app, client = await _env(store, idp)
    ana = await _create(client, "ana")
    gid = await _group(client, "noc-viewers", ana)
    rename = {"op": "replace", "value": {"id": gid, "displayName": "noc-admins"}}
    await client.patch(f"{BASE}/Groups/{gid}", json=_patch(rename))
    assert await _access(store, "ana") == ("admin", False)


async def test_a_rule_may_name_the_providers_identifier(store: Store, idp: FakeIdp) -> None:
    """Entra ID's sign-ins carry a group's object id, and its provisioning sends it beside the
    name: one rule serves both."""
    object_id = "0a1b2c3d-0000-4000-8000-000000000001"
    app, client = await _env(store, idp, rules=(GroupRule(object_id, "editor"),))
    ana = await _create(client, "ana")
    body = {"displayName": "NOC", "externalId": object_id, "members": [{"value": ana}]}
    assert (await client.post(f"{BASE}/Groups", json=body)).status_code == 201
    assert await _access(store, "ana") == ("editor", False)
    landed = await fakeidp.sign_in(authutil.new_client(app), idp, groups=[object_id])
    assert landed.headers["location"] == "/"


# -- what it may not touch -------------------------------------------------------------------------


async def test_an_account_with_a_password_is_out_of_reach(store: Store, idp: FakeIdp) -> None:
    _app, client = await _env(store, idp)
    before = await store.list_users()
    listed = (await client.get(f"{BASE}/Users")).json()
    assert listed["totalResults"] == 0
    for user in before:
        uid, name = user["id"], user["username"]
        assert (await client.get(f"{BASE}/Users/{uid}")).status_code == 404
        off = _patch({"op": "replace", "path": "active", "value": False})
        assert (await client.patch(f"{BASE}/Users/{uid}", json=off)).status_code == 404
        assert (await client.put(f"{BASE}/Users/{uid}", json=_person("x"))).status_code == 404
        assert (await client.delete(f"{BASE}/Users/{uid}")).status_code == 404
        taken = await client.post(f"{BASE}/Users", json=_person(name.upper()))
        assert (taken.status_code, taken.json()["scimType"]) == (409, "uniqueness")
    assert await store.list_users() == before
    uid = await _create(client, "ana")
    renamed = await client.patch(
        f"{BASE}/Users/{uid}", json=_patch({"op": "replace", "path": "userName", "value": "adm"})
    )
    assert renamed.status_code == 409
    assert await store.get_user_by_name("ana") is not None  # and nothing of it was kept


async def test_twice_the_same_is_a_conflict(store: Store, idp: FakeIdp) -> None:
    _app, client = await _env(store, idp)
    await _create(client, "ana")
    again = await client.post(f"{BASE}/Users", json=_person("ANA"))
    assert (again.status_code, again.json()["scimType"]) == (409, "uniqueness")
    await _group(client, "noc-admins")
    again = await client.post(f"{BASE}/Groups", json={"displayName": "NOC-Admins"})
    assert (again.status_code, again.json()["scimType"]) == (409, "uniqueness")


# -- reading ---------------------------------------------------------------------------------------


async def test_filters_pages_and_projections(store: Store, idp: FakeIdp) -> None:
    _app, client = await _env(store, idp)
    ids = [await _create(client, f"user{n}") for n in range(5)]
    gid = await _group(client, "noc-viewers", *ids)

    async def names(**params: Any) -> list[str]:
        answer = await client.get(f"{BASE}/Users", params=params)
        assert answer.status_code == 200, answer.text
        return [r["userName"] for r in answer.json()["Resources"]]

    assert await names(filter='userName eq "USER3"') == ["user3"]
    assert await names(filter='externalId eq "ext-user1"') == ["user1"]
    assert await names(filter='emails[type eq "work"].value eq "user2@isp.example"') == ["user2"]
    assert await names(filter=f'id eq "{ids[4]}" and userName eq "user4"') == ["user4"]
    assert await names(filter='id eq "nothing"') == []
    assert await names(startIndex=2, count=2) == ["user1", "user2"]
    page = (await client.get(f"{BASE}/Users", params={"startIndex": 9, "count": 2})).json()
    assert (page["totalResults"], page["itemsPerPage"], page["startIndex"]) == (5, 0, 9)
    assert (await client.get(f"{BASE}/Users", params={"count": 0})).json()["totalResults"] == 5

    only = await client.get(f"{BASE}/Users/{ids[0]}", params={"attributes": "userName"})
    assert set(only.json()) == {"schemas", "id", "userName"}
    query = {"filter": 'displayName eq "NOC-Viewers"', "excludedAttributes": "members"}
    [group] = (await client.get(f"{BASE}/Groups", params=query)).json()["Resources"]
    assert group["id"] == gid and "members" not in group
    [group] = (await client.get(f"{BASE}/Groups")).json()["Resources"]
    assert len(group["members"]) == 5
    person = (await client.get(f"{BASE}/Users/{ids[0]}")).json()
    assert person["groups"][0]["display"] == "noc-viewers"


@pytest.mark.parametrize(
    ("method", "path", "body", "status", "kind"),
    [
        ("GET", "/Users?filter=userName co \"a\"", None, 400, "invalidFilter"),
        ("GET", "/Users?filter=password eq \"a\"", None, 400, "invalidFilter"),
        ("GET", "/Users?filter=userName eq", None, 400, "invalidFilter"),
        ("GET", "/Users?filter=active eq true", None, 400, "invalidFilter"),
        ("GET", "/Users?count=many", None, 400, "invalidValue"),
        ("GET", "/Users/abc", None, 404, None),
        ("GET", "/Groups/99999999999", None, 404, None),
        ("POST", "/Users", "{", 400, "invalidSyntax"),
        ("POST", "/Users", "[]", 400, "invalidSyntax"),
        ("POST", "/Users", '{"userName": ""}', 400, "invalidValue"),
        ("POST", "/Users", '{"userName": "two words"}', 400, "invalidValue"),
        ("POST", "/Users", '{"userName": "a", "active": "maybe"}', 400, "invalidValue"),
        ("POST", "/Groups", '{"members": []}', 400, "invalidValue"),
        ("PATCH", "/Users/{uid}", '{"Operations": []}', 400, "invalidSyntax"),
        ("PATCH", "/Users/{uid}", '{"Operations": [{"op": "move"}]}', 400, "invalidSyntax"),
        ("PATCH", "/Users/{uid}", '{"Operations": [{"op": "remove"}]}', 400, "noTarget"),
        (
            "PATCH",
            "/Users/{uid}",
            '{"Operations": [{"op": "add", "path": "a b", "value": 1}]}',
            400,
            "invalidPath",
        ),
    ],
)  # fmt: skip
async def test_what_it_cannot_understand_is_refused_in_its_own_words(
    store: Store, idp: FakeIdp, method: str, path: str, body: str | None, status: int, kind: str
) -> None:
    _app, client = await _env(store, idp)
    uid = await _create(client, "ana")
    answer = await client.request(method, BASE + path.replace("{uid}", uid), content=body)
    assert answer.status_code == status, answer.text
    assert answer.headers["content-type"] == door.MEDIA_TYPE
    said = answer.json()
    assert said["schemas"] == ["urn:ietf:params:scim:api:messages:2.0:Error"]
    assert said["status"] == str(status) and said.get("scimType") == kind and said["detail"]


async def test_what_is_not_kept_is_ignored_and_the_rest_is_done(store: Store, idp: FakeIdp) -> None:
    """RFC 7644 §3.3: a mapped title must not stop the deactivation beside it."""
    _app, client = await _env(store, idp)
    enterprise = "urn:ietf:params:scim:schemas:extension:enterprise:2.0:User"
    uid = await _create(client, "ana", title="Engineer", **{enterprise: {"department": "NOC"}})
    answer = await client.patch(
        f"{BASE}/Users/{uid}",
        json=_patch(
            {"op": "Add", "path": "title", "value": "Lead"},
            {"op": "Add", "path": f"{enterprise}:department", "value": "Core"},
            {"op": "Replace", "path": "name.formatted", "value": "Ana S."},
            {"op": "Replace", "path": 'emails[type eq "work"].value', "value": "a@isp.example"},
            {"op": "Replace", "path": f"{scim.USER}:active", "value": False},
        ),
    )
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert (body["active"], body["displayName"]) == (False, "Ana S.")
    assert body["emails"][0]["value"] == "a@isp.example" and "title" not in body

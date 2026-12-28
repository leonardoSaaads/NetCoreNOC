"""ADRs #612, #613 — a broker has its own access to its devices, and lends the NOC its readings.

* what is written is never read back, not by its author, not in the audit log, not in the database;
* it is an admin's, and a custodian of the NOC's vault has nothing to do with it;
* a secret is not carried to another address, where somebody else would receive it;
* the NOC reads through a broker only while **both** sides say so, and either ends it at once;
* and never through a broker of another customer.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from netcorenoc.api.brokers.lending import Lending
from netcorenoc.api.core.stepup_gate import STEP_UP_REQUIRED
from netcorenoc.engine.noc import stepact
from netcorenoc.engine.noc.case_ops import Actor
from netcorenoc.engine.watch.reader import Reader
from netcorenoc.store import Store

import authutil
import snmpagent

A, B = "127.7.1.1", "127.7.1.2"
STEP = {"username": "adm", "password": authutil.PW, "otp": authutil.OTP}
SYS_NAME = "1.3.6.1.2.1.1.5.0"
SECRET = "comm-unity-9"


def _body(host: str, port: int = 161, **more: Any) -> dict[str, Any]:
    return {
        "name": "core",
        "kind": "snmp_community",
        "host": host,
        "port": port,
        "version": "v2c",
        "fields": {"community": SECRET},
        "stepup": STEP,
        **more,
    }


async def _element(store: Store, ip: str, broker_id: int = 1) -> int:
    async with store.lock:
        ne_id = await store.ne_id(ip, 1000.0, broker_id)
        await store.commit()
    return int(ne_id)


async def _customer(admin: Any, slug: str, network: str) -> tuple[int, int]:
    """Another customer, and its broker."""
    org = (await admin.post("/api/organizations", json={"name": slug, "slug": slug})).json()["id"]
    made = await admin.post(
        "/api/brokers",
        json={"organization_id": org, "name": slug, "intake": "cidr", "networks": [network]},
    )
    assert made.status_code == 200, made.text
    return org, int(made.json()["id"])


async def test_it_is_written_and_never_read_back(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    refused = await admin.post("/api/brokers/1/access", json=_body(A, stepup=None))
    assert refused.status_code == 400 and refused.json()["detail"] == STEP_UP_REQUIRED
    made = await admin.post("/api/brokers/1/access", json=_body("127.7.1.0/24"))
    assert made.status_code == 200, made.text
    form = (await admin.get("/api/brokers/1/access")).json()
    v3 = {
        "username": "monitor",
        "auth_protocol": form["auth"][0],
        "auth_key": "auth-pass-11",
        "priv_protocol": form["priv"][0],
        "priv_key": "priv-pass-22",
    }
    v3_body = _body(B, name="v3", kind="snmp_v3", version="", fields=v3)
    made = await admin.post("/api/brokers/1/access", json=v3_body)
    assert made.status_code == 200, made.text
    await _element(store, A)
    listed = await admin.get("/api/brokers/1/access")
    rows = listed.json()["accesses"]
    assert {(r["kind"], r["elements"]) for r in rows} == {("snmp_community", 1), ("snmp_v3", 0)}
    async with store.reading():
        audited = [r for r in await store.audit_all() if r["action"].startswith("broker.")]
        kept = await (await store.conn.execute("SELECT * FROM broker_access")).fetchall()
    assert [r["action"] for r in audited] == ["broker.access.create"] * 2
    everywhere = listed.text + made.text + json.dumps([dict(r) for r in audited])
    everywhere += repr([dict(r) for r in kept])
    for secret in (SECRET, "auth-pass-11", "priv-pass-22"):
        assert secret not in everywhere


@pytest.mark.parametrize(
    ("wrong", "says"),
    [
        ({"host": "core.example.net"}, "host"),
        ({"host": "0.0.0.0/33"}, "host"),
        ({"fields": {"community": ""}}, "fields"),
        ({"fields": {"community": "x", "password": "y"}}, "fields"),
        ({"version": "v3"}, "fields"),
        ({"kind": "ssh_password"}, "kind"),
    ],
)
async def test_what_it_does_not_take(store: Store, wrong: dict[str, Any], says: str) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    out = await admin.post("/api/brokers/1/access", json=_body(**{"host": A, **wrong}))
    assert out.status_code in {400, 422} and says in out.text
    assert SECRET not in out.text


async def test_a_secret_is_not_carried_to_another_address(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    _agent, port = await snmpagent.serve(
        A, snmpagent.lldp("core-a", "00:11:22:33:44:0a", {}), SECRET
    )
    made = (await admin.post("/api/brokers/1/access", json=_body(A, port))).json()["id"]
    at = f"/api/brokers/1/access/{made}"
    for moved in (_body(B, port), _body(A, port + 1), _body("127.0.0.0/8", port)):
        out = await admin.post(at, json={**moved, "fields": None})
        assert out.status_code == 400 and "again" in out.json()["detail"]
    kept = await admin.post(at, json={**_body(A, port, name="the core"), "fields": None})
    assert kept.status_code == 200, kept.text
    await _element(store, A)
    tried = (await admin.post(f"{at}/test", json={})).json()["results"]
    assert [(r["ip"], r["ok"], r["name"]) for r in tried] == [(A, True, "core-a")]
    # The sealed secret is bound to its row: an edit of the database does not move it either.
    async with store.lock:
        await store.conn.execute("UPDATE broker_access SET host = ?", (B,))
        await store.commit()
    assert (await admin.post(f"{at}/test", json={"ip": B})).json()["results"][0]["ok"] is False
    async with store.lock:
        await store.conn.execute("UPDATE broker_access SET host = ?", (A,))
        await store.commit()
    # Off needs no step-up, and is off; on again takes one.
    off = {**_body(A, port, name="the core"), "fields": None, "stepup": None, "enabled": False}
    assert (await admin.post(at, json=off)).status_code == 200
    assert (await admin.post(f"{at}/test", json={})).status_code == 409
    assert (await admin.post(at, json={**off, "enabled": True})).status_code == 400
    gone = await admin.post(f"{at}/delete", json={"stepup": STEP})
    assert gone.status_code == 200 and gone.json()["accesses"] == []


async def test_it_is_the_brokers_admins_and_not_the_vaults(store: Store) -> None:
    """The two worlds: an admin of one customer's NOC sees no broker's access, nor the reverse."""
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    made = (await admin.post("/api/brokers/1/access", json=_body(A))).json()["id"]
    for role in ("viewer", "editor"):
        person = await authutil.client_as(app, role)
        for method, path in (
            ("GET", "/api/brokers/1/access"),
            ("POST", "/api/brokers/1/access"),
            ("POST", f"/api/brokers/1/access/{made}"),
            ("POST", f"/api/brokers/1/access/{made}/delete"),
            ("POST", f"/api/brokers/1/access/{made}/test"),
            ("POST", "/api/brokers/1/share"),
            ("POST", "/api/brokers/1/collector"),
        ):
            out = await person.request(method, path, json={} if method == "POST" else None)
            assert out.status_code == 403, (role, method, path)
    assert (await admin.get("/api/noc/secrets")).json()["secrets"] == []
    async with store.reading():
        assert await store.noc_secret_for(A, ("snmp_community",), customers=[1]) is None


async def test_the_noc_reads_through_a_broker_while_both_sides_say_so(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    agent, port = await snmpagent.serve(
        A, snmpagent.lldp("core-a", "00:11:22:33:44:0a", {}), SECRET
    )
    await admin.post("/api/brokers/1/access", json=_body(A, port))
    await _element(store, A)
    org, _theirs = await _customer(admin, "globex", "10.99.0.0/16")
    lend = Lending(store, Reader(store)).read
    noc, side = "/api/noc/customers/1/brokers", "/api/brokers/1/share"

    async def lent(customer: int = 1) -> bool:
        loan = await lend(A, [customer], [SYS_NAME], 5.0)
        return loan is not None and loan.values.get(SYS_NAME) == b"core-a"

    assert not await lent() and agent.asked == 0
    early = await admin.post(f"{noc}/1", json={"on": True, "stepup": STEP})
    assert early.status_code == 409, "the broker's admin has not offered it"
    assert (await admin.post(side, json={"on": True})).status_code == 400
    offered = await admin.post(side, json={"on": True, "stepup": STEP})
    assert offered.json()["share"]["offered"] is True and offered.json()["share"]["on"] is False
    assert not await lent() and agent.asked == 0, "one side is not enough"
    assert (await admin.post(f"{noc}/1", json={"on": True})).status_code == 400
    taken = await admin.post(f"{noc}/1", json={"on": True, "stepup": STEP})
    (row,) = taken.json()["brokers"]
    assert (row["on"], row["elements"], row["readable"]) == (True, 1, 1)
    assert SECRET not in taken.text and A not in taken.text, "never what the access is"
    assert await lent()
    asked = agent.asked
    assert not await lent(org), "another customer's NOC reads nothing through it"
    for path in (f"/api/noc/customers/{org}/brokers/1", "/api/noc/customers/99/brokers/1"):
        out = await admin.post(path, json={"on": True, "stepup": STEP})
        assert out.status_code == 404
    # Either side ends it, alone and with no step-up.
    assert (await admin.post(side, json={"on": False})).status_code == 200
    assert not await lent() and agent.asked == asked
    again = await admin.post(side, json={"on": True, "stepup": STEP})
    assert again.json()["share"]["on"] is True, "each side has its own switch"
    assert await lent()
    assert (await admin.post(f"{noc}/1", json={"on": False})).json()["brokers"][0]["on"] is False
    assert not await lent()
    async with store.reading():
        said = [r["action"] for r in await store.audit_all()]
    assert said.count("broker.share") == 3 and said.count("noc.broker.use") == 2


async def test_only_a_custodian_takes_it_and_only_of_what_they_see(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    await admin.post("/api/brokers/1/share", json={"on": True, "stepup": STEP})
    org, theirs = await _customer(admin, "globex", "10.99.0.0/16")
    await admin.post(f"/api/brokers/{theirs}/share", json={"on": True, "stepup": STEP})
    await authutil.set_scope(store, {"roles": {"editor": ["noc:1"], "viewer": ["noc:1"]}})
    editor = await authutil.client_as(app, "editor")
    seen = await editor.get("/api/noc/customers/1/brokers")
    assert seen.status_code == 200 and seen.json()["may_change"] is False
    step = {**STEP, "username": authutil.ROLE_USER["editor"]}
    out = await editor.post("/api/noc/customers/1/brokers/1", json={"on": True, "stepup": step})
    assert out.status_code == 403, "an editor who is no custodian"
    assert (await editor.get(f"/api/noc/customers/{org}/brokers")).status_code == 404
    out = await editor.post(f"/api/noc/customers/{org}/brokers/{theirs}", json={"on": True})
    assert out.status_code == 404
    out = await admin.post(f"/api/noc/customers/1/brokers/{theirs}", json={"on": True})
    assert out.status_code == 404, "a broker is one customer's"


async def test_a_step_uses_the_nocs_own_credential_first_and_the_brokers_when_lent(
    store: Store,
) -> None:
    """A routine asks the device by itself: with the vault's, and with the broker's only when the
    vault has none — each said in the audit log as what it was."""
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    says = {SYS_NAME: "core-a"}
    agent, port = await snmpagent.serve(A, says, SECRET)
    await admin.post("/api/brokers/1/access", json=_body(A, port))
    await _element(store, A)
    lend, who = Lending(store, Reader(store)).read, Actor("system", "routine", "system", None)

    async def step(customer: int = 1) -> tuple[bool, str]:
        do = {"snmp_get": {"oids": [SYS_NAME]}}
        out = await stepact.act(store, None, A, who, do, 10.0, customers=[customer], lend=lend)
        return out.ok, out.output or out.detail

    async def used() -> list[str]:
        async with store.reading():
            rows = await store.audit_all()
        return [r["object_type"] for r in rows if r["action"] == "noc.exec"]

    ok, why = await step()
    assert not ok and "no SNMP credential agents may use" in why and agent.asked == 0
    for path in ("/api/brokers/1/share", "/api/noc/customers/1/brokers/1"):
        said = await admin.post(path, json={"on": True, "stepup": STEP})
        assert said.status_code == 200, said.text
    ok, read = await step()
    assert ok and "core-a" in read and SECRET not in read
    assert await used() == ["broker"]
    # One of the NOC's own, for this device: from now on it is that one, and the broker rests.
    own, own_port = await snmpagent.serve(A, says, "the-nocs-own")
    kept = await admin.post(
        "/api/noc/secrets",
        json={
            "name": "core snmp",
            "kind": "snmp_community",
            "access_level": "view_only",
            "host": A,
            "port": own_port,
            "protocol_version": "v2c",
            "monitor": False,
            "fields": {"community": "the-nocs-own"},
        },
    )
    assert kept.status_code == 200, kept.text
    on = f"/api/noc/secrets/{kept.json()['id']}/agents"
    assert (await admin.post(on, json={"enabled": True, "stepup": STEP})).status_code == 200
    before = agent.asked
    assert (await step())[0] and own.asked and agent.asked == before
    assert sorted(await used()) == ["broker", "noc_secret"]
    # The broker's side stops: the NOC's own is untouched, as the broker's was by the vault.
    await admin.post("/api/brokers/1/share", json={"on": False})
    assert (await step())[0]

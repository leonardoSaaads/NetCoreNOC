"""ADR #608 — who is wired to whom, read from the devices themselves over LLDP.

Against real SNMP agents (`snmpagent.py`), through the vault, the round and the routes:

* both ends of a cable describe one cable, each by its own port's name, whatever number LLDP gives;
* a device that changed nothing but was asked by SNMPv1 reads the same;
* **a neighbour is an element of the same customer or nobody**, however well the address fits;
* a cable outlives the cut that makes its devices forget each other, and goes when it is moved;
* nothing is read until an admin says so, nor with a credential no custodian released;
* a reader is shown the cables whose two ends they see.
"""

from __future__ import annotations

import json
import time
from typing import Any

import pytest

from netcorenoc.engine.noc import lldp, snmp
from netcorenoc.engine.noc.wiring import EVERY_S, Wiring, meta_key
from netcorenoc.ingest.vocabulary import cabling
from netcorenoc.store import Store
from netcorenoc.store.network.wiring import KEEP_S

import authutil
import snmpagent

A, B, C = "127.7.0.1", "127.7.0.2", "127.7.0.3"
MAC = {A: "00:11:22:33:44:0a", B: "00:11:22:33:44:0b", C: "00:11:22:33:44:0c"}
STEP = {"username": "adm", "password": authutil.PW, "otp": authutil.OTP}


def _facing(at: int, address: str, name: str, port: str, **more: Any) -> dict[str, Any]:
    return {
        "at": at,
        "address": address,
        "chassis": MAC.get(address, "02:00:00:00:00:01"),
        "name": name,
        "port": port,
        **more,
    }


#: A's port 7 to B's Gi0/2, which B numbers 2 in its interfaces and 14 in LLDP, and calls by its
#: bare number when it speaks to A; B's port 3 to C.
ESTATE = {
    A: snmpagent.lldp(
        "core-a",
        MAC[A],
        {1: "xe-0/0/0", 7: "xe-0/0/1"},
        [_facing(7, B, "agg-b", "14", kind=7, desc="GigabitEthernet0/2")],
        numbers={7: 3},
    ),
    B: snmpagent.lldp(
        "agg-b",
        MAC[B],
        {1: "GigabitEthernet0/1", 2: "GigabitEthernet0/2", 3: "GigabitEthernet0/3"},
        [
            _facing(2, A, "core-a", "xe-0/0/1"),
            _facing(3, "", "ACC-C", "eth0"),
            _facing(1, "10.99.0.1", "somebody-else", "ge-1"),
        ],
        numbers={2: 14},
    ),
    C: snmpagent.lldp("acc-c", MAC[C], {1: "eth0"}),
}


async def _credential(admin: Any, host: str, port: int, **more: Any) -> int:
    made = await admin.post(
        "/api/noc/secrets",
        json={
            "name": f"read {host}",
            "kind": "snmp_community",
            "access_level": "view_only",
            "host": host,
            "port": port,
            "protocol_version": "v2c",
            "fields": {"community": "public"},
            **more,
        },
    )
    assert made.status_code == 200, made.text
    sid = int(made.json()["id"])
    out = await admin.post(f"/api/noc/secrets/{sid}/agents", json={"enabled": True, "stepup": STEP})
    assert out.status_code == 200, out.text
    return sid


async def _element(store: Store, ip: str, broker_id: int = 1) -> int:
    async with store.lock:
        ne_id = await store.ne_id(ip, 1000.0, broker_id)
        await store.commit()
    return int(ne_id)


async def _ports(admin: Any, ne_id: int) -> set[tuple[str, str, str]]:
    body = (await admin.get(f"/api/elements/{ne_id}")).json()
    return {(c["port"], c["device"], c["far_port"]) for c in body["cables"]}


async def test_the_cables_are_read_and_each_is_one(store: Store) -> None:
    wiring = Wiring(store)
    _engine, _queue, app = await authutil.make_env(store, wiring=wiring)
    admin = await authutil.client_as(app, "admin")
    ne = {}
    for ip, tables in ESTATE.items():
        ne[ip] = await _element(store, ip)
        _agent, port = await snmpagent.serve(ip, tables)
        await _credential(admin, ip, port, **({"protocol_version": "v1"} if ip == C else {}))
    now = time.time()
    assert await wiring.due(now) == [], "nothing is read until an admin says so"
    first = (await admin.get("/api/brokers/1/signals")).json()["wiring"]
    assert (first["on"], first["elements"], first["readable"]) == (False, 3, 3)
    on = await admin.post("/api/brokers/1/signals", json={"wiring": {"on": True, "now": True}})
    assert on.json()["wiring"]["waiting"] is True
    await wiring.turn(now)

    said = (await admin.get("/api/brokers/1/signals")).json()["wiring"]
    assert (said["read"], said["cables"], said["waiting"]) == (3, 2, False)
    assert said["strangers"] == ["somebody-else"] and said["failed"] == []
    assert await _ports(admin, ne[A]) == {("xe-0/0/1", "agg-b", "GigabitEthernet0/2")}
    assert await _ports(admin, ne[B]) == {
        ("GigabitEthernet0/2", "core-a", "xe-0/0/1"),
        ("GigabitEthernet0/3", "acc-c", "eth0"),
    }
    drawn = (await admin.get("/api/graph")).json()["cables"]
    assert {(c["a_id"], c["b_id"], c["n"]) for c in drawn} == {(ne[A], ne[B], 1), (ne[B], ne[C], 1)}
    async with store.reading():
        rows = await store.cables([1])
        audited = [r for r in await store.audit_all() if r["action"] == "ingest.wiring.read"]
    assert {(r["a_index"], r["z_index"]) for r in rows} == {(7, 2), (3, 1)}
    assert json.loads(audited[0]["details"])["cables"] == 2
    assert await wiring.due(now + 60) == [] and await wiring.due(now + EVERY_S) == [1]


async def test_a_cable_outlives_the_cut_and_goes_when_it_is_moved(store: Store) -> None:
    wiring = Wiring(store)
    _engine, _queue, app = await authutil.make_env(store, wiring=wiring)
    admin = await authutil.client_as(app, "admin")
    ne = {ip: await _element(store, ip) for ip in ESTATE}
    agents = {}
    for ip, tables in ESTATE.items():
        agents[ip], port = await snmpagent.serve(ip, tables)
        await _credential(admin, ip, port)
    now = time.time()
    await wiring.round(1, now)
    before = await _ports(admin, ne[A])

    def says(ip: str, tables: dict[str, Any]) -> None:
        fresh = snmpagent.Agent(tables, "public")
        agents[ip].values, agents[ip].order = fresh.values, fresh.order

    # The fibre is cut: neither end lists the other any more. The cable is still what was there.
    says(A, snmpagent.lldp("core-a", MAC[A], {1: "xe-0/0/0", 7: "xe-0/0/1"}))
    says(B, snmpagent.lldp("agg-b", MAC[B], {2: "GigabitEthernet0/2"}))
    last = await wiring.round(1, now + 60)
    assert last["cables"] == 0 and await _ports(admin, ne[A]) == before
    # A week later nobody has put it back.
    await wiring.round(1, now + KEEP_S + 61)
    assert await _ports(admin, ne[A]) == set()

    # Moved: A's port now faces C, so it no longer faces B — at once.
    says(A, ESTATE[A])
    await wiring.round(1, now + KEEP_S + 100)
    assert await _ports(admin, ne[A]) == before
    moved = [_facing(7, C, "acc-c", "eth0")]
    says(A, snmpagent.lldp("core-a", MAC[A], {1: "xe-0/0/0", 7: "xe-0/0/1"}, moved))
    await wiring.round(1, now + KEEP_S + 200)
    assert await _ports(admin, ne[A]) == {("xe-0/0/1", "acc-c", "eth0")}


async def test_a_neighbour_is_never_another_customers_element(store: Store) -> None:
    """Two customers use the same address, and each device's neighbour fits the other's element."""
    wiring = Wiring(store)
    _engine, _queue, app = await authutil.make_env(store, wiring=wiring)
    admin = await authutil.client_as(app, "admin")
    made = await admin.post("/api/organizations", json={"name": "Globex", "slug": "globex"})
    other = made.json()["id"]
    made = await admin.post(
        "/api/brokers",
        json={
            "organization_id": other,
            "name": "Globex",
            "intake": "cidr",
            "networks": [f"{C}/32"],
        },
    )
    assert made.status_code == 200, made.text
    theirs = int(made.json()["id"])
    mine = await _element(store, A)
    far = await _element(store, B, theirs)
    tables = snmpagent.lldp("core-a", MAC[A], {7: "xe-0/0/1"}, [_facing(7, B, "agg-b", "Gi0/2")])
    _agent, port = await snmpagent.serve(A, tables)
    _agent, far_port = await snmpagent.serve(B, ESTATE[B])
    await _credential(admin, A, port)
    await _credential(admin, B, far_port, customer_id=other)
    async with store.lock:
        await store.commit()
    for broker in (1, theirs):
        last = await wiring.round(broker, time.time())
        assert last["read"] == 1 and last["cables"] == 0
    assert last["strangers"], "they are named as strangers, to their own customer"
    assert await _ports(admin, mine) == set() and await _ports(admin, far) == set()
    by_hand = await admin.post(
        f"/api/elements/{mine}/cables", json={"port": "xe-0/0/1", "far_id": far}
    )
    assert by_hand.status_code == 404, "nor by hand"

    # An element handed to the other customer leaves its cables behind.
    near = await _element(store, C)
    tie = await admin.post(f"/api/elements/{mine}/cables", json={"port": "x", "far_id": near})
    assert tie.status_code == 200 and await _ports(admin, mine) == {("x", C, "")}
    moved = await admin.post(f"/api/entities/{near}/organization", json={"organization_id": other})
    assert moved.status_code == 200, moved.text
    assert await _ports(admin, mine) == set() == await _ports(admin, near)
    assert (await admin.get("/api/graph")).json()["cables"] == []


async def test_a_device_goes_by_its_own_name_until_somebody_names_it(store: Store) -> None:
    wiring = Wiring(store)
    _engine, _queue, app = await authutil.make_env(store, wiring=wiring)
    admin = await authutil.client_as(app, "admin")
    port, ne = 0, {}
    for ip in (A, B):
        ne[ip] = await _element(store, ip)
        _agent, port = await snmpagent.serve(ip, ESTATE[ip], port=port)
    await _credential(admin, "127.0.0.0/8", port)
    said = await admin.post(
        "/api/labels", json={"kind": "ne", "id": ne[B], "label": "The one in the hall"}
    )
    assert said.status_code == 200, said.text
    await admin.post("/api/brokers/1/signals", json={"wiring": {"on": True, "now": True}})
    await wiring.turn(time.time())

    async def names() -> dict[int, str]:
        return {n["id"]: n["label"] for n in (await admin.get("/api/graph")).json()["nodes"]}

    assert await names() == {ne[A]: "core-a", ne[B]: "The one in the hall"}
    async with store.lock:
        await store.names_said([(ne[A], "core-a.example.net"), (ne[B], "core-b2")], 2000.0)
        await store.commit()
    assert await names() == {ne[A]: "core-a.example.net", ne[B]: "The one in the hall"}


async def test_only_a_released_credential_is_used_and_a_deaf_device_is_named(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def quick(row: Any, fields: Any, roots: Any) -> lldp.Values:
        return await snmp.walk(row, fields, roots, timeout=0.2)

    wiring = Wiring(store, quick)
    _engine, _queue, app = await authutil.make_env(store, wiring=wiring)
    admin = await authutil.client_as(app, "admin")
    ne = {ip: await _element(store, ip) for ip in (A, B, C)}
    agent, port = await snmpagent.serve(A, ESTATE[A])
    held = await _credential(admin, A, port)
    off = await admin.post(f"/api/noc/secrets/{held}/agents", json={"enabled": False})
    assert off.status_code == 200, off.text
    _wrong, other = await snmpagent.serve(B, ESTATE[B], community="not-this")
    await _credential(admin, B, other)
    last = await wiring.round(1, time.time())
    assert agent.asked == 0, "a credential its custodian did not release is not used"
    assert (last["elements"], last["asked"], last["read"]) == (3, 1, 0)
    view = (await admin.get("/api/brokers/1/signals")).json()["wiring"]
    assert [(f["ne_id"], f["device"]) for f in view["failed"]] == [(ne[B], B)]
    assert "no answer" in view["failed"][0]["why"]


async def test_one_credential_reads_a_customers_whole_network(store: Store) -> None:
    """A community is a network's as a rule: said once, for the network (ADR #608). It reads that
    customer's devices and nobody else's, the device's own credential comes first, and no agent is
    lent it, since a lease is for one device."""
    wiring = Wiring(store)
    _engine, _queue, app = await authutil.make_env(store, wiring=wiring)
    admin = await authutil.client_as(app, "admin")
    port, agents = 0, {}
    for ip in (A, B, C):
        await _element(store, ip)
        agents[ip], port = await snmpagent.serve(ip, ESTATE[ip], port=port)
    other = await admin.post("/api/organizations", json={"name": "Other", "slug": "other"})
    async with store.lock:
        await store.conn.execute(
            "UPDATE ne SET organization_id = ? WHERE ip = ?::inet", (other.json()["id"], C)
        )
        await store.commit()
    whole = await _credential(admin, "127.0.0.0/8", port, customer_id=1)
    await _credential(admin, B, port, customer_id=1, fields={"community": "wrong"})
    wired = (await admin.get("/api/brokers/1/signals")).json()["wiring"]
    assert (wired["elements"], wired["readable"]) == (3, 2), "the other customer's has none"
    await admin.post("/api/brokers/1/signals", json={"wiring": {"on": True, "now": True}})
    await wiring.turn(time.time())
    assert agents[A].asked > 0, "the network's community reached a device in it"
    assert agents[B].asked == agents[C].asked == 0, "B by its own, and wrong; C is another's"
    async with store.reading():
        for host, kind, found in (
            (A, "snmp_community", whole),
            ("192.0.2.1", "snmp_community", None),
            ("core-1.example.net", "snmp_community", None),
        ):
            row = await store.noc_secret_for(host, (kind,), customers=[1])
            assert (row and row["id"]) == found, host
    key = await authutil.make_token(store, "scout", "viewer")
    async with store.reading():
        token = next(t for t in await store.list_tokens() if t["name"] == "scout")
    named = await admin.post(
        "/api/noc/grants",
        json={"subject": f"token:{token['id']}", "role": "agent", "enabled": True, "stepup": STEP},
    )
    assert named.status_code == 200, named.text
    agent = authutil.new_client(app)
    agent.headers["Authorization"] = f"Bearer {key}"
    offered = (await agent.get("/api/noc/agent")).json()["secrets"]
    assert [s["host"] for s in offered] == [B]
    lent = await agent.post(f"/api/noc/secrets/{whole}/lease", json={"purpose": "x"})
    assert lent.status_code == 404


async def test_a_reader_sees_the_cables_between_what_they_see(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    a, b, c = [await _element(store, ip) for ip in (A, B, C)]
    one = await admin.post(f"/api/elements/{b}/cables", json={"port": "p2", "far_id": a})
    await admin.post(f"/api/elements/{b}/cables", json={"port": "p3", "far_id": c})
    assert (await admin.post(f"/api/elements/{b}/cables", json={"far_id": b})).status_code == 422
    await authutil.set_scope(store, {"roles": {"viewer": [f"{A}/32", f"{B}/32"]}})
    viewer = await authutil.client_as(app, "viewer")
    assert (await viewer.post(f"/api/elements/{b}/cables", json={"far_id": a})).status_code == 403
    seen = (await viewer.get(f"/api/elements/{b}")).json()
    assert [cable["port"] for cable in seen["cables"]] == ["p2"]
    drawn = (await viewer.get("/api/graph")).json()["cables"]
    assert [(x["a_id"], x["b_id"]) for x in drawn] == [(a, b)]
    async with store.lock:  # an inventory tells of the first of them too, by its own port names
        await store.cables_said("plugin:1", [(a, "port 2", None, b, "", None)], time.time())
        await store.commit()
    drawn = (await admin.get("/api/graph")).json()["cables"]
    assert {(e["a_id"], e["b_id"], e["n"]) for e in drawn} == {(a, b, 1), (b, c, 1)}
    (cable, *_) = (await admin.get(f"/api/elements/{a}")).json()["cables"]
    assert [said["source"] for said in cable["said"]] == ["hand", "plugin:1"]
    assert (cable["port"], cable["far_port"]) == ("port 2", "p2")  # each end by who names it
    gone = await admin.delete(f"/api/elements/{a}/cables/{one.json()['id']}")
    assert gone.status_code == 200
    assert (await admin.delete(f"/api/elements/{a}/cables/{one.json()['id']}")).status_code == 404


async def test_a_proxys_devices_are_not_read_from_here(store: Store) -> None:
    wiring = Wiring(store)
    _engine, _queue, app = await authutil.make_env(store, wiring=wiring)
    admin = await authutil.client_as(app, "admin")
    made = await admin.post(
        "/api/brokers", json={"organization_id": 1, "name": "Site", "intake": "proxy"}
    )
    site = made.json()["id"]
    assert (await admin.get(f"/api/brokers/{site}/signals")).json()["wiring"] is None
    out = await admin.post(f"/api/brokers/{site}/signals", json={"wiring": {"on": True}})
    assert out.status_code == 409
    async with store.lock:
        await store.set_meta(meta_key(site), '{"lldp": true}')
        await store.commit()
    assert await wiring.due(time.time()) == []


def test_the_newer_table_and_the_odd_ones_are_understood() -> None:
    """LLDP-V2-MIB, whose local port is an ifIndex; and what some agents leave out or make up."""
    row, address = "1.3.111.2.802.1.1.13.1.4.1.1", "1.3.111.2.802.1.1.13.1.4.2.1.3"
    values: dict[str, bytes | int | str] = {
        "1.3.6.1.2.1.31.1.1.1.1.9": b"et-0/0/9",
        f"{row}.5.0.9.1.4": 4,
        f"{row}.6.0.9.1.4": bytes.fromhex("00112233440b"),
        f"{row}.7.0.9.1.4": 3,
        f"{row}.8.0.9.1.4": bytes.fromhex("0011223344ff"),
        f"{row}.9.0.9.1.4": b"uplink\x00 to core",
        f"{row}.10.0.9.1.4": b"agg-b",
        f"{address}.0.9.1.4.1.10.0.0.2": 2,  # no length before the address
        f"{address}.0.9.1.4.1.4.127.0.0.1": 2,  # managed at its own localhost
        f"{address}.0.9.1.4.2.16.1": 2,  # cut short
    }
    (seen,) = lldp.read(values).neighbours
    assert (seen.port, seen.index, seen.addresses) == ("et-0/0/9", 9, ("10.0.0.2",))
    assert seen.said == ("uplink to core", "00:11:22:33:44:ff") and seen.chassis == MAC[B]


@pytest.mark.parametrize(
    ("lldp_says", "netbox_says", "cables"),
    [
        ([("GigabitEthernet0/0/1", "Eth1/2")], [("Gi0/0/1", "")], 1),
        ([("Ots0/0/0/0", "Ots0/0/0/2")], [("east", "west")], 1),  # nothing says it is another
        ([("xe-0/0/1", "xe-0/0/1")], [("xe-0/0/2", "xe-0/0/2")], 2),
        ([("Ethernet1/1", "")], [("Eth1/1", ""), ("Eth1/2", "")], 2),
        ([("ether1", "ether1"), ("ether2", "ether2")], [("LAG a", "x"), ("LAG b", "y")], 2),
        ([("p1", "xe-0/0/1")], [("uplink", "xe-0/0/9"), ("uplink", "xe-0/0/1")], 2),
    ],
)
def test_a_cable_two_sources_tell_of_is_one(
    lldp_says: list[tuple[str, str]], netbox_says: list[tuple[str, str]], cables: int
) -> None:
    told = [
        {"a_ne_id": 1, "a_port": a, "z_ne_id": 2, "z_port": z, "source": source}
        for source, says in (("lldp", lldp_says), ("plugin:1", netbox_says))
        for a, z in says
    ]
    for tellings in (told, told[::-1]):
        found = cabling.one_each(tellings)
        assert len(found) == cables
        assert sorted(map(id, (t for cable in found for t in cable))) == sorted(map(id, told))
        assert all(len({t["source"] for t in cable}) == len(cable) for cable in found)


def test_a_name_two_elements_share_joins_nobody() -> None:
    near = lldp.Device(
        name="a", neighbours=(lldp.Neighbour("p1", 1, (), "", "switch", ("Gi0/1",)),)
    )
    twins = {1: near, 2: lldp.Device(name="switch"), 3: lldp.Device(name="Switch")}
    found, strangers = lldp.cables(twins, lambda _ne, _address: None)
    assert found == set() and len(strangers) == 1

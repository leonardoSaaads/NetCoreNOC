"""ADR #612 — a broker's devices behind a proxy are read by it, with what the server lends it.

The proxy is told what to read and with which access in the answers to its own calls. What these
hold: a round behind a proxy ends as one read from here; **the access is never on that host's
disk, in its log or in its status**, and goes with the job; each proxy is given its own broker's
and no other's; and an old proxy, or an old server, goes on without.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path
from typing import Any

import pytest

from netcorenoc.engine.watch.reader import Job, Reader
from netcorenoc.engine.watch.silence import Watch
from netcorenoc.engine.watch.wiring import Wiring
from netcorenoc.ingest.wire import snmpread
from netcorenoc.proxy import forwarder
from netcorenoc.proxy.reads import Reads
from netcorenoc.store import Store

import authutil
import snmpagent

A, B = "127.7.2.1", "127.7.2.2"
STEP = {"username": "adm", "password": authutil.PW, "otp": authutil.OTP}
SECRET = "only-in-memory-77"
SYS_NAME = "1.3.6.1.2.1.1.5.0"
MAC = "00:11:22:33:44:0a"
BEAT = {"stream": "s" * 16, "first": 1, "last": 0, "version": "1", "records": []}


async def _site(admin: Any, name: str, port: int) -> dict[str, Any]:
    """A broker behind a proxy, with an access to its devices."""
    made = await admin.post(
        "/api/brokers", json={"organization_id": 1, "name": name, "intake": "proxy"}
    )
    broker: dict[str, Any] = made.json()
    out = await admin.post(
        f"/api/brokers/{broker['id']}/access",
        json={
            "name": "all",
            "kind": "snmp_community",
            "host": "127.7.2.0/24",
            "port": port,
            "fields": {"community": f"{SECRET}-{name}"},
            "stepup": STEP,
        },
    )
    assert out.status_code == 200, out.text
    return broker


def _proxy(app: Any, token: str, where: Path) -> forwarder.Forwarder:
    door, loop = authutil.new_client(app), asyncio.get_running_loop()

    def post(body: bytes) -> tuple[int, dict[str, Any]]:
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        call = door.post("/api/brokers/ingest", content=body, headers=headers)
        response = asyncio.run_coroutine_threadsafe(call, loop).result(timeout=10)
        return response.status_code, response.json()

    config = forwarder.ProxyConfig(server="http://127.0.0.1", token=token, spool_dir=where)
    return forwarder.Forwarder(config, post=post)


async def _until(done: asyncio.Task[Any], *proxies: forwarder.Forwarder) -> None:
    """The proxies call as their own loop would, until the round is over."""
    ends = time.monotonic() + 20
    while not done.done() and time.monotonic() < ends:
        for proxy in proxies:
            await asyncio.to_thread(proxy.heartbeat)
        await asyncio.sleep(0.3)
    await done


async def test_a_round_behind_a_proxy_and_nothing_left_on_its_host(
    store: Store, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    reader = Reader(store)
    wiring, watch = Wiring(store, reader), Watch(store, lambda _alarm: asyncio.sleep(0))
    engine, _queue, app = await authutil.make_env(store, reader=reader, wiring=wiring, watch=watch)

    async def spool(_records: list[bytes]) -> bool:
        return True

    engine.proxy_spool = spool
    admin = await authutil.client_as(app, "admin")
    far = {"at": 7, "address": B, "chassis": MAC, "name": "agg-b", "port": "Gi0/2"}
    tables = snmpagent.lldp("core-a", MAC, {7: "xe-0/0/1"}, [far])
    agent, port = await snmpagent.serve(A, tables, f"{SECRET}-North")
    north, south = await _site(admin, "North", port), await _site(admin, "South", port)
    async with store.lock:
        for ip in (A, B):
            await store.ne_id(ip, 1000.0, north["id"])
        await store.commit()
    await watch.load()
    ours = _proxy(app, north["token"], tmp_path / "north")
    theirs = _proxy(app, south["token"], tmp_path / "south")
    try:
        for proxy in (ours, theirs):
            await asyncio.to_thread(proxy.heartbeat)
        on = {"wiring": {"on": True, "now": True}}
        out = await admin.post(f"/api/brokers/{north['id']}/signals", json=on)
        assert out.status_code == 200, out.text
        await _until(asyncio.create_task(wiring.turn(time.time())), ours, theirs)
        said = (await admin.get(f"/api/brokers/{north['id']}/signals")).json()["wiring"]
        assert (said["read"], said["cables"]) == (1, 1) and agent.asked > 0
        listed = (await admin.get(f"/api/brokers/{north['id']}/access")).json()["accesses"]
        assert listed[0]["used_at"] is not None

        await asyncio.to_thread(ours.write_status)
        kept = b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
        assert kept and SECRET.encode() not in kept
        assert SECRET not in caplog.text and SECRET not in repr(vars(ours.reads))
        assert not theirs.reads.results and theirs.reads.pace, "asked for nothing of the other's"
    finally:
        ours.close()
        theirs.close()


async def test_each_proxy_is_given_its_own_brokers_access(store: Store) -> None:
    reader = Reader(store)
    _engine, _queue, app = await authutil.make_env(store, reader=reader)
    admin = await authutil.client_as(app, "admin")
    north, south = await _site(admin, "North", 161), await _site(admin, "South", 161)
    waits = asyncio.create_task(
        reader.read({"id": north["id"], "intake": "proxy"}, [Job(A, get=(SYS_NAME,))], within=5)
    )
    while not reader.left.get(north["id"]):
        await asyncio.sleep(0.01)
    door = authutil.new_client(app)
    given = {}
    for site in (south, north):
        beat = {
            "stream": "s" * 16,
            "first": 1,
            "last": 0,
            "version": "1",
            "records": [],
            "reads": "",
        }
        headers = {"Authorization": f"Bearer {site['token']}"}
        engine_down = await door.post("/api/brokers/ingest", json=beat, headers=headers)
        assert engine_down.status_code == 503, "no spool, no answer: and no credential either"
        assert SECRET not in engine_down.text
        given[site["id"]] = json.dumps(await reader.orders(site["id"]))
    assert SECRET not in given[south["id"]]
    assert f"{SECRET}-North" in given[north["id"]] and "South" not in given[north["id"]]
    assert SECRET not in json.dumps(await reader.orders(north["id"])), "given once"
    waits.cancel()


def test_a_job_is_done_once_and_its_access_goes_with_it() -> None:
    asked: list[str] = []

    def read(ip: str, port: int, access: snmpread.Access, **_what: Any) -> snmpread.Values:
        asked.append(access.community)
        return {SYS_NAME: b"core-a"}

    reads = Reads(read)
    assert not reads.due(), "a server that asks for no readings is not called for them"
    access = {"r1": {"port": 161, "version": "v2c", "fields": {"community": SECRET}}}
    job = {"id": "j1", "ip": A, "get": [SYS_NAME], "walk": [], "use": ["r1"]}
    order = {"reads": {"pace": 2, "access": access, "jobs": [job]}}
    reads.take(order)
    reads.take(order)
    ends = time.monotonic() + 5
    while not reads.results and time.monotonic() < ends:
        time.sleep(0.01)
    assert asked == [SECRET] and SECRET not in repr(vars(reads))
    told = reads.body()
    assert told and SECRET not in told
    reads.take({"reads": {"pace": 2}})
    assert reads.body() == "", "told once"
    reads.take({})
    assert not reads.due(), "a server that no longer speaks of them"
    reads.close()


@pytest.mark.parametrize("junk", ["%%", "bm90IHppcHBlZA==", "eJwDAAAAAAE="])
async def test_what_is_no_reading_never_costs_a_trap(store: Store, junk: str) -> None:
    reader = Reader(store)
    engine, _queue, app = await authutil.make_env(store, reader=reader)

    async def spool(_records: list[bytes]) -> bool:
        return True

    engine.proxy_spool = spool
    admin = await authutil.client_as(app, "admin")
    site = await _site(admin, "North", 161)
    beat = {**BEAT, "reads": junk}
    out = await authutil.new_client(app).post(
        "/api/brokers/ingest", json=beat, headers={"Authorization": f"Bearer {site['token']}"}
    )
    assert out.status_code == 200 and out.json()["accepted"] == 0

"""ADR #606 — a broker's syslog through the HTTP routes and the proxy's door.

* an admin switches it on, sees what came, and makes a line an alarm by writing the message;
* an operator reads what an element, or a situation's elements, logged — within what they may see;
* a proxy is told what to let in, and its count reaches the broker's page.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from netcorenoc.engine.operate.engine import Engine
from netcorenoc.engine.watch.silence import Watch
from netcorenoc.ingest.vocabulary import own
from netcorenoc.ingest.wire import sysline
from netcorenoc.store import Store

import authutil
import util

FAN = b"<188>chassisd[12]: Fan tray 2 has failed (rpm 0)"


async def _hear(engine: Engine, device: str, *datagrams: bytes) -> None:
    now = time.time()
    assert await engine._commit_batch([sysline.read(device, d, now) for d in datagrams])


async def _on(admin: Any, broker_id: int = 1, **said: Any) -> dict[str, Any]:
    body = {"syslog": {"on": True, "level": 5, "per_s": 100, **said}}
    out = await admin.post(f"/api/brokers/{broker_id}/signals", json=body)
    assert out.status_code == 200, out.text
    return dict(out.json())


async def test_a_line_becomes_an_alarm_when_an_admin_writes_its_message(store: Store) -> None:
    engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    first = (await admin.get("/api/brokers/1/signals")).json()["syslog"]
    assert first["on"] is False, "off until somebody asks for it"
    assert (await _on(admin))["syslog"]["on"] is True
    await _hear(engine, "10.0.0.7", FAN, FAN)

    seen = (await admin.get("/api/brokers/1/syslog")).json()
    assert [(line["text"], line["n"]) for line in seen["lines"]] == [
        ("Fan tray 2 has failed (rpm 0)", 2)
    ]
    message = {"name": "Fan failed", "severity": "minor", "raise": "Fan tray {slot} has failed"}
    tried = (await admin.post("/api/brokers/1/syslog/try", json=message)).json()
    assert (tried["tried"], tried["raise"]) == (1, 1)
    assert tried["found"][0]["named"] == {"slot": "2"}

    saved = await admin.post("/api/brokers/1/syslog/messages", json=message)
    assert saved.status_code == 200, saved.text
    message_id = saved.json()["id"]
    await _hear(engine, "10.0.0.7", FAN)
    async with store.lock:
        cur = await store.conn.execute(
            "SELECT c.oid, a.instance FROM alarm a JOIN alarm_class c ON c.id = a.class_id"
        )
        assert [tuple(r) for r in await cur.fetchall()] == [(f"{own.SYSLOG}.2.{message_id}", "2")]
        said = (await store.catalogue()).resolve(f"{own.SYSLOG}.2.{message_id}")
        assert (said.name, said.severity) == ("Fan failed", "minor")
    page = (await admin.get("/api/brokers/1/signals")).json()["syslog"]
    assert page["counts"]["alarms"] == 1 and page["messages"] == 1

    changed = await admin.post(
        "/api/brokers/1/syslog/messages", json={**message, "id": message_id, "name": "Fan tray"}
    )
    assert changed.json()["id"] == message_id
    gone = await admin.delete(f"/api/brokers/1/syslog/messages/{message_id}")
    assert gone.status_code == 200
    again = await admin.post("/api/brokers/1/syslog/messages", json=message)
    assert again.json()["id"] == message_id + 1, "its alarm's OID is never another message's"
    rows = {r["action"] for r in (await admin.get("/api/audit?limit=20")).json()}
    assert {"ingest.syslog.message", "ingest.syslog.message.delete"} <= rows


async def test_a_message_that_cannot_be_used_is_refused_in_words(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    said = {"name": "x", "severity": "minor", "raise": "{port} went down"}
    out = await admin.post("/api/brokers/1/syslog/messages", json=said)
    assert out.status_code == 422 and "begin with a few letters" in out.json()["detail"]
    missing = await admin.post("/api/brokers/1/syslog/messages", json={**said, "id": 5})
    assert missing.status_code == 404
    assert (await admin.get("/api/brokers/99/syslog")).status_code == 404
    editor = await authutil.client_as(app, "editor")
    assert (await editor.post("/api/brokers/1/syslog/messages", json=said)).status_code == 403


async def test_an_operator_reads_what_a_situations_devices_logged(store: Store) -> None:
    engine, queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    await _on(admin)
    now = time.time()
    await util.drive(engine, queue, [util.event("10.0.0.7", ts=now)])
    await _hear(engine, "10.0.0.7", FAN)
    await _hear(engine, "10.0.0.8", b"<188>app: another device's own business")
    async with store.lock:
        cur = await store.conn.execute("SELECT situation_id FROM situation_alarm")
        row = await cur.fetchone()
        assert row is not None
        ne_id = await store.ne_id("10.0.0.7", now)
        await store.commit()
    editor = await authutil.client_as(app, "editor")
    lines = (await editor.get(f"/api/situations/{row[0]}/syslog")).json()
    assert [line["text"] for line in lines] == ["Fan tray 2 has failed (rpm 0)"]
    assert (await editor.get(f"/api/elements/{ne_id}/syslog")).json() == lines
    assert lines[0]["name"] is None, "nobody named it"
    named = {"kind": "ne", "id": ne_id, "label": "agg-7"}
    assert (await editor.post("/api/labels", json=named)).status_code == 200
    again = (await editor.get(f"/api/situations/{row[0]}/syslog")).json()
    assert [(line["device"], line["name"]) for line in again] == [(lines[0]["device"], "agg-7")]
    assert (await editor.get("/api/elements/999/syslog")).status_code == 404
    assert (await editor.get("/api/situations/999/syslog")).status_code == 404
    viewer = await authutil.client_as(app, "viewer")
    assert (await viewer.get(f"/api/elements/{ne_id}/syslog")).status_code == 403


async def test_a_proxy_is_told_what_to_let_in_and_says_what_it_counted(store: Store) -> None:
    queue: asyncio.Queue[Any] = asyncio.Queue()
    watch = Watch(store, queue.put)
    engine, _queue, app = await authutil.make_env(store, watch=watch)
    admin = await authutil.client_as(app, "admin")

    async def spool(_records: list[bytes]) -> bool:
        return True

    engine.proxy_spool = spool
    made = await admin.post(
        "/api/brokers", json={"organization_id": 1, "name": "Site", "intake": "proxy"}
    )
    broker_id, token = int(made.json()["id"]), made.json()["token"]
    await watch.load()
    door = authutil.new_client(app)
    headers = {"Authorization": f"Bearer {token}"}
    beat = {"stream": "s" * 16, "first": 1, "last": 0, "version": "1", "records": [], "orders": ""}
    given = (await door.post("/api/brokers/ingest", json=beat, headers=headers)).json()["orders"]
    assert given["syslog"] == [broker_id, False, 5, 100.0]
    await _on(admin, broker_id, level=4, per_s=20)
    told = {**beat, "orders": given["revision"], "syslog": [40, 3, 2, 1]}
    after = (await door.post("/api/brokers/ingest", json=told, headers=headers)).json()["orders"]
    assert after["syslog"] == [broker_id, True, 4, 20.0], "a change reaches it at its next call"
    page = (await admin.get(f"/api/brokers/{broker_id}/signals")).json()["syslog"]
    assert page["counts"] == {"taken": 40, "off": 3, "level": 2, "quota": 1, "alarms": 0}

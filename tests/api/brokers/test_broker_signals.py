"""ADR #605 — what a broker hears besides traps, through the HTTP routes and the proxy's door.

* an admin sees and changes how a broker's elements are asked, and every change is audited;
* an element's silence can be made no alarm, by an admin alone;
* the proxy's door gives the list to a proxy that holds another one, and takes what it heard — and
  answers an older proxy as it always did.
"""

from __future__ import annotations

from typing import Any

from netcorenoc.engine.watch.silence import Watch
from netcorenoc.ingest.vocabulary import own
from netcorenoc.store import Store

import authutil


async def _proxy_broker(admin: Any) -> tuple[int, dict[str, str]]:
    made = await admin.post(
        "/api/brokers", json={"organization_id": 1, "name": "Site", "intake": "proxy"}
    )
    assert made.status_code == 200, made.text
    return int(made.json()["id"]), {"Authorization": f"Bearer {made.json()['token']}"}


async def test_an_admin_sets_how_elements_are_asked_and_it_is_audited(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    first = (await admin.get("/api/brokers/1/signals")).json()
    assert first["watch"] == {
        "on": True,
        "every_s": 60,
        "after": 3,
        "answering": 0,
        "silent": 0,
        "never": 0,
        "off": 0,
    }
    said = {"on": True, "every_s": 120, "after": 5}
    out = await admin.post("/api/brokers/1/signals", json={"watch": said})
    assert out.status_code == 200, out.text
    assert (await admin.get("/api/brokers/1/signals")).json()["watch"]["every_s"] == 120
    # Each field given is changed, and no other: asking to read now does not turn a thing off.
    for body in ({"wiring": {"on": True}}, {"wiring": {"now": True}}, {"watch": {"after": 4}}):
        out = await admin.post("/api/brokers/1/signals", json=body)
    now = out.json()
    assert (now["wiring"]["on"], now["wiring"]["waiting"]) == (True, True)
    assert (now["watch"]["every_s"], now["watch"]["after"]) == (120, 4)
    rows = (await admin.get("/api/audit?limit=5")).json()
    assert "ingest.signals" in {r["action"] for r in rows}

    assert (await admin.get("/api/brokers/99/signals")).status_code == 404
    bad = await admin.post("/api/brokers/1/signals", json={"watch": {"every_s": 1}})
    assert bad.status_code == 422, "not every second: it is somebody's network"
    for role in ("editor", "viewer"):
        person = await authutil.client_as(app, role)
        assert (await person.get("/api/brokers/1/signals")).status_code == 403
        assert (await person.post("/api/elements/1/watch", json={"on": False})).status_code == 403


async def test_one_elements_silence_can_be_no_alarm(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    async with store.lock:
        ne_id = await store.ne_id("10.0.0.7", 1000.0)
        await store.commit()
    out = await admin.post(f"/api/elements/{ne_id}/watch", json={"on": False})
    assert out.json() == {"ne_id": ne_id, "on": False}
    assert (await admin.get("/api/brokers/1/signals")).json()["watch"]["off"] == 1
    assert (await admin.get(f"/api/elements/{ne_id}")).json()["reach"]["state"] == "off"
    row = (await admin.get("/api/inventory")).json()["elements"][0]
    assert row["reach"]["state"] == "off"
    assert (await admin.post("/api/elements/999/watch", json={"on": False})).status_code == 404


async def test_a_proxy_is_told_whom_to_ask_and_its_answers_are_judged(store: Store) -> None:
    said: list[Any] = []

    async def say(alarm: Any) -> None:
        said.append(alarm)

    async def spool(records: list[bytes]) -> bool:
        return True

    watch = Watch(store, say)
    engine, _queue, app = await authutil.make_env(store, watch=watch)
    engine.proxy_spool = spool
    admin = await authutil.client_as(app, "admin")
    broker_id, token = await _proxy_broker(admin)
    async with store.lock:
        await store.ne_id("10.0.0.7", 1000.0, broker_id)
        await store.commit()
    await watch.load()
    anonymous = authutil.new_client(app)
    beat = {"stream": "s" * 16, "first": 1, "last": 0, "version": "1", "records": []}
    old = (await anonymous.post("/api/brokers/ingest", json=beat, headers=token)).json()
    assert isinstance(old["orders"], str), "a proxy that said nothing of it is sent the name alone"
    new = await anonymous.post("/api/brokers/ingest", json={**beat, "orders": ""}, headers=token)
    given = new.json()["orders"]
    assert given["watch"]["hosts"] == {"10.0.0.7": ""} and given["revision"] == old["orders"]

    def heard(at: float, answers: dict[str, Any], silent: list[str]) -> dict[str, Any]:
        turn = {"at": at, "answers": answers, "silent": silent}
        return {**beat, "orders": given["revision"], "heard": turn}

    async def tell(body: dict[str, Any]) -> int:
        out = await anonymous.post("/api/brokers/ingest", json=body, headers=token)
        return int(out.status_code)

    assert await tell(heard(1, {"10.0.0.7": [1.5, "icmp"]}, [])) == 200
    for turn in range(2, 5):
        assert await tell(heard(turn, {}, ["10.0.0.7"])) == 200
    (alarm,) = said
    assert (alarm.device, alarm.trap_oid, alarm.broker) == ("10.0.0.7", own.SILENT, broker_id)
    assert await tell(heard(9, {"10.0.0.7": [1.5, "a word"]}, [])) == 422

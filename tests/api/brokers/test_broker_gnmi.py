"""ADR #612 — a broker's gNMI collector asks which devices to subscribe to, and with what.

The answer holds passwords. So: only the collector's own token opens it, and it names one broker;
the token is made once and ends at once; the answer never travels in the clear; and what the
broker reads SNMP with, or another broker's devices, are never in it.
"""

from __future__ import annotations

from typing import Any

import httpx

from netcorenoc.store import Store

import authutil

STEP = {"username": "adm", "password": authutil.PW, "otp": authutil.OTP}
DOOR = "/api/brokers/gnmi/targets"


def _access(host: str, password: str, **more: Any) -> dict[str, Any]:
    return {
        "name": host,
        "kind": "gnmi",
        "host": host,
        "fields": {"username": "telemetry", "password": password},
        "stepup": STEP,
        **more,
    }


async def _asks(app: Any, token: str, *, client: str = "127.0.0.1", tls: bool = False) -> Any:
    transport = httpx.ASGITransport(app=app, client=(client, 40000))
    base = "https://noc.example.net" if tls else "http://noc.example.net"
    async with httpx.AsyncClient(transport=transport, base_url=base) as collector:
        return await collector.get(DOOR, headers={"Authorization": f"Bearer {token}"})


async def test_the_collector_is_given_its_brokers_devices(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    made = await admin.post(
        "/api/brokers",
        json={"organization_id": 1, "name": "B", "intake": "cidr", "networks": ["10.9.0.0/16"]},
    )
    other = int(made.json()["id"])
    async with store.lock:
        for ip, broker in (("10.1.0.1", 1), ("10.1.0.2", 1), ("10.2.0.1", 1), ("10.9.0.1", other)):
            await store.ne_id(ip, 1000.0, broker)
        await store.commit()
    versions = next(
        k["versions"]
        for k in (await admin.get("/api/brokers/1/access")).json()["kinds"]
        if k["id"] == "gnmi"
    )
    for body in (
        _access("10.1.0.0/16", "for-the-network", version=versions[0]),
        _access("10.1.0.2", "for-the-one", port=9339, version=versions[-1]),
    ):
        out = await admin.post("/api/brokers/1/access", json=body)
        assert out.status_code == 200, out.text
    theirs = await admin.post(
        f"/api/brokers/{other}/access", json=_access("10.9.0.0/16", "not-yours")
    )
    assert theirs.status_code == 200, theirs.text
    community = {"kind": "snmp_community", "fields": {"community": "snmp-only"}, "version": "v2c"}
    await admin.post("/api/brokers/1/access", json=_access("10.2.0.0/16", "x") | community)

    refused = await admin.post("/api/brokers/1/collector", json={"on": True})
    assert refused.status_code == 400, "it takes a step-up"
    given = await admin.post("/api/brokers/1/collector", json={"on": True, "stepup": STEP})
    token = given.json()["token"]
    assert token and token not in (await admin.get("/api/brokers/1/access")).text

    told = await _asks(app, token)
    assert told.status_code == 200, told.text
    assert {n: (t["address"], t["password"], t["skip-verify"]) for n, t in told.json().items()} == {
        "10.1.0.1": ("10.1.0.1:57400", "for-the-network", versions[0] != "TLS"),
        "10.1.0.2": ("10.1.0.2:9339", "for-the-one", versions[-1] != "TLS"),
    }
    seen = (await admin.get("/api/brokers/1/access")).json()["collector"]
    assert seen["seen_at"] and seen["targets"] == 2

    # In the clear from another host: refused before anything is looked up. Over HTTPS: given.
    assert (await _asks(app, token, client="198.51.100.7")).status_code == 403
    assert (await _asks(app, token, client="198.51.100.7", tls=True)).status_code == 200
    # Any other token is nobody's, the proxy's own among them, and guesses are few.
    codes = [(await _asks(app, f"ncg_{n}", tls=True)).status_code for n in range(5)]
    assert codes[:3] == [401] * 3 and codes[-1] == 429
    ended = await admin.post("/api/brokers/1/collector", json={"on": False})
    assert ended.status_code == 200 and ended.json()["token"] is None


async def test_a_new_token_ends_the_one_before(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    first, second = [
        (await admin.post("/api/brokers/1/collector", json={"on": True, "stepup": STEP})).json()[
            "token"
        ]
        for _ in range(2)
    ]
    assert (await _asks(app, first)).status_code == 401
    assert (await _asks(app, second)).json() == {}
    await admin.post("/api/brokers/1/collector", json={"on": False})
    assert (await _asks(app, second)).status_code == 401
    async with store.reading():
        text = repr([dict(r) for r in await store.audit_all()])
    assert first not in text and second not in text

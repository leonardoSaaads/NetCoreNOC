"""Each broker's own SNMP policy (ADR #525): stored apart, decoded by the union, applied per broker.

What is proved here, end to end through the HTTP routes and the engine's gate:

* a broker follows the Default broker's policy until an admin gives it its own;
* the receiver is given what *any* broker accepts, and the engine refuses, per broker, what that
  broker does not — a community one network uses is not accepted for another;
* "follow the Default's again" removes the broker's own, and removing the broker forgets it;
* one SNMPv3 user name means one set of keys on the appliance; no secret is ever returned.
"""

from __future__ import annotations

from typing import Any

from netcorenoc.crosscutting.process.runtime import RuntimeConfig
from netcorenoc.engine.operate.snmp_gate import SnmpGate
from netcorenoc.ingest.pipeline import records
from netcorenoc.ingest.wire import snmpconf
from netcorenoc.ingest.wire.events import QuarantinedPacket, TrapEvent
from netcorenoc.ingest.wire.receiver import TrapParseError, parse_trap
from netcorenoc.store import Store

import authutil
import trap_replay

OID = "1.3.6.1.4.1.1271.2.1.1"
USER = {
    "name": "noc",
    "auth": "SHA-256",
    "priv": "none",
    "auth_passphrase": "auth-passphrase-1",
}


async def _env(store: Store) -> tuple[Any, Any, RuntimeConfig, Any, int]:
    pushed: list[snmpconf.SnmpPolicy] = []
    runtime = RuntimeConfig(allowlist="", retention_days=7.0, on_snmp_change=pushed.append)
    engine, _queue, app = await authutil.make_env(store, runtime=runtime)
    admin = await authutil.client_as(app, "admin")
    made = await admin.post(
        "/api/brokers",
        json={"organization_id": 1, "name": "Sul", "intake": "cidr", "networks": ["10.9.0.0/16"]},
    )
    assert made.status_code == 200, made.text
    return engine, app, runtime, admin, int(made.json()["id"])


async def _arrive(
    engine: Any, runtime: RuntimeConfig, store: Store, source: str, community: str
) -> TrapEvent | QuarantinedPacket:
    """A v2c trap from `source` as the receiver decodes it (with what any broker accepts) and as
    the engine admits it (with its broker's own part)."""
    async with store.lock:
        key = await store.community_hmac_key()
    wire = trap_replay.encode_trap(OID, [], community, 7)
    try:
        event = parse_trap(source, wire, 1.0, key, runtime.accepted())
    except TrapParseError as exc:  # no broker accepts it: the receiver's own refusal
        return QuarantinedPacket(source=source, raw=b"", reason=f"decoder:{exc}", ts=1.0)
    return engine.lanes.admit(event)  # type: ignore[no-any-return]


def test_the_union_accepts_what_any_broker_does_and_keeps_the_appliances_replay_window() -> None:
    base = snmpconf.SnmpPolicy(v3=False, communities=(snmpconf.Community("a" * 64, "a"),))
    own = snmpconf.SnmpPolicy(v1=False, time_window=False)
    merged = snmpconf.union(base, [own])
    assert (merged.v1, merged.v2c, merged.v3) == (True, True, True)
    assert merged.communities == ()  # one broker accepts any community: so does the decoder
    assert merged.time_window is True  # the Default broker's, never switched off by another
    assert snmpconf.union(base, []) is base
    narrow = snmpconf.SnmpPolicy(communities=(snmpconf.Community("b" * 64, "b"),))
    assert {c.digest for c in snmpconf.union(base, [narrow]).communities} == {"a" * 64, "b" * 64}


def test_one_user_name_means_one_set_of_keys() -> None:
    mine = snmpconf.UsmUser("noc", "SHA", auth_key=b"1" * 20)
    theirs = snmpconf.UsmUser("noc", "SHA", auth_key=b"2" * 20)
    policy = snmpconf.SnmpPolicy(users={b"noc": mine})
    assert snmpconf.user_clashes(policy, {"Norte": snmpconf.SnmpPolicy(users={b"noc": mine})}) == []
    clash = snmpconf.user_clashes(policy, {"Norte": snmpconf.SnmpPolicy(users={b"noc": theirs})})
    assert clash and "Norte" in clash[0]


def test_the_version_crosses_the_process_boundary() -> None:
    event = TrapEvent(device="10.0.0.1", trap_oid=OID, ts=1.0, community_tag="t", snmp="v1")
    back = records.decode(records.as_list(event))
    assert isinstance(back, TrapEvent) and back.snmp == "v1" and back.port == 0
    plain = TrapEvent(device="10.0.0.1", trap_oid=OID, ts=1.0)
    assert len(records.as_list(plain)) == 7  # a record from before ADR #525 reads as it did
    assert SnmpGate().refusal(2, plain) is None  # one policy: the decoder applied it


async def test_a_broker_follows_the_default_until_it_has_its_own(store: Store) -> None:
    _engine, _app, runtime, admin, sul = await _env(store)
    try:
        follows = (await admin.get(f"/api/brokers/{sul}/snmp")).json()
        assert follows["own"] is False and follows["follows"] == "Default"
        assert follows["communities"]["any"] is True
        saved = await admin.post(
            f"/api/brokers/{sul}/snmp",
            json={"communities": {"any": False, "add": ["sul-only"]}, "time_window": False},
        )
        assert saved.status_code == 200, saved.text
        assert "sul-only" not in saved.text
        mine = (await admin.get(f"/api/brokers/{sul}/snmp")).json()
        assert mine["own"] is True and mine["follows"] is None
        assert mine["time_window"] is True  # the replay window is the appliance's
        default = (await admin.get("/api/brokers/1/snmp")).json()
        assert default["is_default"] is True and default["communities"]["any"] is True
    finally:
        await admin.aclose()
    assert sul in runtime.broker_snmp
    async with store.lock:
        rows = [r for r in await store.audit_all() if r["action"] == "snmp.config.change"]
    assert rows and rows[-1]["object_type"] == "broker" and rows[-1]["object_id"] == str(sul)


async def test_each_broker_refuses_what_it_does_not_accept(store: Store) -> None:
    engine, _app, runtime, admin, sul = await _env(store)
    try:
        own = {"communities": {"any": False, "add": ["sul-only"]}}
        assert (await admin.post(f"/api/brokers/{sul}/snmp", json=own)).status_code == 200
        # Sul accepts its community alone; the Default (any community) takes both.
        refused = await _arrive(engine, runtime, store, "10.9.0.5", "public")
        assert isinstance(refused, QuarantinedPacket) and refused.reason == "community-not-accepted"
        assert refused.raw == b""  # no payload past the decoder
        assert isinstance(await _arrive(engine, runtime, store, "10.9.0.5", "sul-only"), TrapEvent)
        assert isinstance(await _arrive(engine, runtime, store, "10.1.0.1", "public"), TrapEvent)
        # The Default narrows to its own community: Sul's is still decoded (the union), and it
        # is refused for the Default's network — never accepted where it does not belong.
        base = {"communities": {"any": False, "add": ["base-only"]}}
        assert (await admin.post("/api/brokers/1/snmp", json=base)).status_code == 200
        crossed = await _arrive(engine, runtime, store, "10.1.0.1", "sul-only")
        assert isinstance(crossed, QuarantinedPacket) and crossed.reason == "community-not-accepted"
        assert isinstance(await _arrive(engine, runtime, store, "10.9.0.5", "sul-only"), TrapEvent)
        counted = (await admin.get(f"/api/brokers/{sul}/snmp")).json()["refusals"]
        assert counted == {"community-not-accepted": 1}
        # Following the Default again: Sul takes the Default's community and refuses its old one.
        back = await admin.post(f"/api/brokers/{sul}/snmp/follow")
        assert back.status_code == 200 and back.json()["own"] is False
        assert isinstance(await _arrive(engine, runtime, store, "10.9.0.5", "base-only"), TrapEvent)
        gone = await _arrive(engine, runtime, store, "10.9.0.5", "sul-only")
        assert isinstance(gone, QuarantinedPacket)  # no broker accepts it now: the decoder refuses
        assert gone.reason == "decoder:community-not-accepted"
        assert (await admin.post("/api/brokers/1/snmp/follow")).status_code == 409
    finally:
        await admin.aclose()
    assert sul not in runtime.broker_snmp


async def test_a_user_name_with_other_keys_is_refused_and_no_secret_returns(store: Store) -> None:
    _engine, app, _runtime, admin, sul = await _env(store)
    viewer = await authutil.client_as(app, "viewer")
    try:
        assert (await admin.post("/api/snmp", json={"users": [USER]})).status_code == 200
        other = {**USER, "auth_passphrase": "another-passphrase"}
        clash = await admin.post(f"/api/brokers/{sul}/snmp", json={"users": [other]})
        assert clash.status_code == 409 and "Default" in clash.json()["detail"]
        same = await admin.post(f"/api/brokers/{sul}/snmp", json={"users": [USER]})
        assert same.status_code == 200, same.text
        body = (await admin.get(f"/api/brokers/{sul}/snmp")).json()
        assert body["users"][0]["name"] == "noc"
        assert "auth-passphrase-1" not in str(body) + same.text
        assert (await viewer.get(f"/api/brokers/{sul}/snmp")).status_code == 403
        assert (await admin.get("/api/brokers/999/snmp")).status_code == 404
    finally:
        await admin.aclose()
        await viewer.aclose()

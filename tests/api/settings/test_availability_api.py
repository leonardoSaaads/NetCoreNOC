"""Settings → System → Availability, a broker's own part, `/api/metrics` and the CLI (ADR #540)."""

from __future__ import annotations

import asyncio
import base64
import json
import time
from pathlib import Path
from typing import Any

import asyncpg
import httpx
import pytest

import walls
from netcorenoc.api import create_app
from netcorenoc.crosscutting.process.settings import Settings
from netcorenoc.engine.operate import availdb
from netcorenoc.engine.operate.availability import Availability
from netcorenoc.ingest.wire.receiver import QueueItem
from netcorenoc.main import Engine
from netcorenoc.store import Store
from netcorenoc.store.cli import availability as cli

import authutil

DAY = 86_400.0


async def _env(store: Store) -> tuple[Any, Availability]:
    """`authutil.make_env`, holding on to the checks the app serves."""
    queue: asyncio.Queue[QueueItem] = asyncio.Queue()
    engine = Engine(store, queue)
    await engine.start()
    await authutil.make_users(store)
    watch = Availability(engine)
    return create_app(engine, rate_capacity=100000.0, availability=watch), watch


def _checks(body: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["key"]: c for c in body["checks"]}


async def _broker(store: Store, name: str = "North") -> int:
    async with store.lock:
        broker_id = await store.create_broker(
            name=name,
            slug=name.lower(),
            organization_id=1,
            description="",
            intake="cidr",
            udp_port=None,
            networks="10.9.0.0/24",
            token_hash=None,
            token_hint=None,
            actor="adm",
            now=time.time(),
        )
        await store.commit()
    return broker_id


def _outside(app: Any, address: str = "192.0.2.7") -> httpx.AsyncClient:
    """A client calling from another host, as an outside monitor does."""
    transport = httpx.ASGITransport(app=app, client=(address, 40000))
    return httpx.AsyncClient(transport=transport, base_url=authutil.ORIGIN)


async def test_a_fresh_appliance_says_it_could_not_be_recovered(store: Store) -> None:
    app, watch = await _env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        body = (await admin.get("/api/availability")).json()
    finally:
        await admin.aclose()
    checks = _checks(body)
    assert (
        checks["backup"]["state"] == "warn" and "No successful backup" in checks["backup"]["detail"]
    )
    assert checks["drill"]["state"] == "warn" and "never restored" in checks["drill"]["detail"]
    # One host: failover is a gap to name, not a fault to shout about.
    assert checks["failover"]["state"] == "off"
    assert checks["probe"]["state"] == "off"  # no outside monitor is expected until one is set
    assert body["database"]["failover"]["hosts"] and body["database"]["error"] is None
    assert "password" not in str(body["database"]).lower()
    assert body["database"]["server"]["standby"] is False
    # What the banner shows: the two overdue warnings, nothing that is merely not set up.
    assert len(watch.warnings()) == 2
    assert body["thresholds"] == body["defaults"]


async def test_a_recorded_backup_and_drill_clear_their_warnings_and_stay_as_recorded(
    store: Store, db_url: str
) -> None:
    app, _watch = await _env(store)
    now = time.time()
    admin = await authutil.client_as(app, "admin")
    try:
        backup = {
            "kind": "backup",
            "tool": "pg_dump",
            "started_at": now - 120,
            "finished_at": now - 60,
            "ok": True,
            "bytes": 1_048_576,
            "detail": "nightly",
        }
        drill = {
            "kind": "restore_drill",
            "tool": "pg_restore",
            "started_at": now - 7200,
            "finished_at": now - 3600,
            "ok": True,
            "detail": "fresh host, 58 min",
        }
        for record in (backup, drill):
            saved = await admin.post("/api/availability/records", json=record)
            assert saved.status_code == 200, saved.text
        body = (await admin.get("/api/availability")).json()
    finally:
        await admin.aclose()
    checks = _checks(body)
    assert checks["backup"]["state"] == "ok" and checks["drill"]["state"] == "ok"
    assert checks["drill"]["took_s"] == pytest.approx(3600, abs=1)
    recent = body["backups"]["recent"]
    assert {r["recorded_by"] for r in recent} == {"adm"} and len(recent) == 2
    assert body["backups"]["last_good"]["backup"]["bytes"] == 1_048_576
    actions = [r["action"] for r in await store.list_audit(10)]
    assert actions.count("backup.record") == 2
    # Evidence: no one rewrites or removes a record, the schema's owner included.
    async with store.lock:
        await walls.assert_append_only(store, db_url, "UPDATE backup_run SET ok = false")
        await walls.assert_append_only(store, db_url, "DELETE FROM backup_run")
        await walls.assert_append_only(store, db_url, "TRUNCATE backup_run")


async def test_a_failed_backup_does_not_count_as_one(store: Store) -> None:
    app, _watch = await _env(store)
    now = time.time()
    admin = await authutil.client_as(app, "admin")
    try:
        failed = {
            "kind": "base_backup",
            "tool": "pg_basebackup",
            "started_at": now - 60,
            "finished_at": now - 30,
            "ok": False,
            "detail": "disk full",
        }
        assert (await admin.post("/api/availability/records", json=failed)).status_code == 200
        body = (await admin.get("/api/availability")).json()
    finally:
        await admin.aclose()
    assert _checks(body)["backup"]["state"] == "warn"
    assert body["backups"]["recent"][0]["ok"] is False and body["backups"]["last_good"] == {}


async def test_a_record_out_of_order_or_from_the_future_is_refused(store: Store) -> None:
    app, _watch = await _env(store)
    now = time.time()
    admin = await authutil.client_as(app, "admin")
    try:
        base = {"kind": "backup", "tool": "pg_dump", "ok": True}
        backwards = {**base, "started_at": now, "finished_at": now - 10}
        future = {**base, "started_at": now, "finished_at": now + DAY}
        bad_tool = {**base, "tool": "pg dump; rm", "started_at": now - 5, "finished_at": now}
        bad_kind = {**base, "kind": "snapshot", "started_at": now - 5, "finished_at": now}
        for body in (backwards, future, bad_tool, bad_kind):
            refused = await admin.post("/api/availability/records", json=body)
            assert refused.status_code == 422, (body, refused.text)
    finally:
        await admin.aclose()
    assert await store.backup_runs(5) == []


async def test_thresholds_are_bounded_saved_audited_and_zero_turns_a_check_off(
    store: Store,
) -> None:
    app, _watch = await _env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        for body in (
            {},
            {"disk_pct": 20},
            {"spool_pct": 100},
            {"backup_max_age_h": -1},
            {"probe_max_age_s": 5},
            {"sla": 99.9},
        ):
            refused = await admin.post("/api/availability/thresholds", json=body)
            assert refused.status_code == 422, (body, refused.text)
        saved = await admin.post(
            "/api/availability/thresholds",
            json={"disk_pct": 90, "backup_max_age_h": 0, "probe_max_age_s": 300},
        )
        assert saved.status_code == 200, saved.text
        body = (await admin.get("/api/availability")).json()
    finally:
        await admin.aclose()
    assert body["thresholds"]["disk_pct"] == 90 and body["thresholds"]["spool_pct"] == 50
    checks = _checks(body)
    assert checks["backup"]["state"] == "off"  # off, and said to be off — never "healthy"
    assert checks["probe"]["state"] == "warn" and "never called" in checks["probe"]["detail"]
    rows = [r for r in await store.list_audit(10) if r["action"] == "availability.change"]
    assert len(rows) == 1 and rows[0]["object_id"] == "thresholds"
    details = json.loads(rows[0]["details"])
    assert details["before"]["disk_pct"] == 85 and details["after"]["disk_pct"] == 90


async def test_an_outside_probe_is_seen_and_the_hosts_own_check_is_not(store: Store) -> None:
    app, watch = await _env(store)
    local = authutil.new_client(app)  # 127.0.0.1: the container's own health check
    outside = _outside(app)
    try:
        assert (await local.get("/readyz")).status_code == 200
        assert watch.probes.seen == {}
        assert (await outside.get("/readyz")).status_code == 200
        assert (await outside.get("/healthz")).status_code == 200
        assert (await outside.get("/api/me")).status_code == 401  # not a probe
    finally:
        await local.aclose()
        await outside.aclose()
    assert set(watch.probes.seen) == {"/readyz", "/healthz"}
    assert watch.probes.seen["/readyz"]["last_from"] == "192.0.2.7"
    from netcorenoc.engine.operate import availability as checks

    async with store.lock:
        await checks.save_thresholds(store, {"probe_max_age_s": 600})
        await store.commit()
    assert _checks(await watch.refresh())["probe"]["state"] == "ok"
    watch.clock = lambda: time.time() + 3600  # an hour with no outside call
    assert _checks(await watch.refresh())["probe"]["state"] == "warn"


async def test_a_standby_is_not_ready(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    """A server in recovery accepts the connection and refuses every write: ready it is not, so
    a load balancer or an orchestrator sends nothing to an appliance that reached one."""
    app, _watch = await _env(store)

    async def in_recovery() -> bool:
        return True

    client = authutil.new_client(app)
    try:
        assert (await client.get("/readyz")).status_code == 200
        monkeypatch.setattr(store, "in_recovery", in_recovery)
        assert (await client.get("/readyz")).status_code == 503
        assert (await client.get("/healthz")).status_code == 200  # alive, only not ready
    finally:
        await client.aclose()


async def test_a_broker_gone_quiet_warns_once_its_silence_alert_is_set(store: Store) -> None:
    app, watch = await _env(store)
    north = await _broker(store)
    admin = await authutil.client_as(app, "admin")
    try:
        part = (await admin.get(f"/api/brokers/{north}/availability")).json()
        assert part["broker"]["silence_alert_s"] is None and part["checks"] == []
        assert {c["key"] for c in part["appliance"]} >= {"backup", "drill", "failover"}
        for seconds in (60, 604_801, "x"):
            refused = await admin.post(
                f"/api/brokers/{north}/availability", json={"silence_alert_s": seconds}
            )
            assert refused.status_code == 422, refused.text
        saved = await admin.post(
            f"/api/brokers/{north}/availability", json={"silence_alert_s": 900}
        )
        assert saved.status_code == 200, saved.text
        part = (await admin.get(f"/api/brokers/{north}/availability")).json()
        assert part["broker"]["silence_alert_s"] == 900
        assert [c["state"] for c in part["checks"]] == ["warn"]
        assert "has never sent a trap" in part["checks"][0]["detail"]
        assert any("North" in w for w in watch.warnings())
        cleared = await admin.post(
            f"/api/brokers/{north}/availability", json={"silence_alert_s": None}
        )
        assert cleared.status_code == 200
        assert (await admin.get(f"/api/brokers/{north}/availability")).json()["checks"] == []
        for method in ("get", "post"):
            missing = await getattr(admin, method)(
                "/api/brokers/9999/availability",
                **({"json": {"silence_alert_s": 900}} if method == "post" else {}),
            )
            assert missing.status_code == 404, (method, missing.text)
    finally:
        await admin.aclose()
    rows = [r for r in await store.list_audit(20) if r["action"] == "availability.change"]
    assert [r["object_id"] for r in rows] == [str(north), str(north)]


async def test_only_an_admin_reads_or_changes_availability(store: Store) -> None:
    app, _watch = await _env(store)
    north = await _broker(store)
    now = time.time()
    calls: list[tuple[str, str, dict[str, Any] | None]] = [
        ("get", "/api/availability", None),
        ("post", "/api/availability/thresholds", {"disk_pct": 90}),
        (
            "post",
            "/api/availability/records",
            {
                "kind": "backup",
                "tool": "pg_dump",
                "started_at": now - 5,
                "finished_at": now,
                "ok": True,
            },
        ),
        ("get", f"/api/brokers/{north}/availability", None),
        ("post", f"/api/brokers/{north}/availability", {"silence_alert_s": 900}),
    ]
    for role in ("viewer", "editor"):
        client = await authutil.client_as(app, role)
        try:
            for method, path, body in calls:
                kwargs = {"json": body} if body is not None else {}
                answer = await getattr(client, method)(path, **kwargs)
                assert answer.status_code == 403, (role, method, path, answer.text)
        finally:
            await client.aclose()
    anonymous = authutil.new_client(app)
    try:
        assert (await anonymous.get("/api/availability")).status_code == 401
        assert (await anonymous.get("/api/metrics")).status_code == 401
    finally:
        await anonymous.aclose()
    assert await store.backup_runs(5) == []


async def test_metrics_are_prometheus_text_and_withheld_from_a_scoped_reader(
    store: Store,
) -> None:
    app, watch = await _env(store)
    await _broker(store)
    await watch.refresh()
    token = await authutil.make_token(store, "prometheus", "viewer")
    scraper = _outside(app)
    scraper.headers["Authorization"] = f"Bearer {token}"
    try:
        answer = await scraper.get("/api/metrics")
        assert answer.status_code == 200, answer.text
        assert answer.headers["content-type"].startswith("text/plain; version=0.0.4")
        text = answer.text
        assert "# TYPE netcorenoc_traps_classified_total counter" in text
        assert 'netcorenoc_availability_check{check="backup",state="warn"} 1' in text
        assert "netcorenoc_db_hosts 1" in text and "netcorenoc_db_reconnects_total 0" in text
        assert "North" not in text  # brokers are labelled by id, never by a customer's name
        assert watch.probes.seen["/api/metrics"]["last_from"] == "192.0.2.7"
        for line in text.splitlines():
            assert line.startswith("#") or line.split(" ")[0].startswith("netcorenoc_"), line
        await authutil.set_scope(store, {"roles": {"viewer": ["10.0.0.0/24"]}})
        scoped = await scraper.get("/api/metrics")
    finally:
        await scraper.aclose()
    assert scoped.status_code == 200
    assert "netcorenoc_scoped 1" in scoped.text
    assert "traps_classified" not in scoped.text and "availability_check" not in scoped.text


# -- the command line ----------------------------------------------------------------------------


def _key_file(tmp_path: Path, key: bytes, name: str = "kept-apart.key") -> Path:
    path = tmp_path / name
    path.write_text(base64.b64encode(key).decode("ascii"), encoding="ascii")
    return path


def test_only_a_wal_receiver_counts_toward_point_in_time_recovery() -> None:
    """A standby's slot keeps WAL for the standby, not for a restore. A receiver's slot with nothing
    streaming from it is set up but stopped, not "not set up" (seen after a lab failover, #540)."""

    def check(*slots: dict[str, Any], **role: Any) -> tuple[str, str]:
        given = {"archive_mode": "off", "archiver": {}, **role}
        given["slots"] = [{"type": "physical", "wal_status": "reserved", **s} for s in slots]
        out = availdb.archive(given, None)
        return out["state"], out["detail"]

    standby = {"name": "pg2", "active": True, "receiver": False}
    receiver = {"name": "netcorenoc_wal", "active": True, "receiver": True}
    assert check(standby)[0] == "off"
    assert check(standby, receiver) == ("ok", "WAL is kept (WAL receiver on slot netcorenoc_wal).")
    state, detail = check(standby, {**receiver, "active": False, "receiver": False})
    assert state == "warn" and detail.startswith("Slot netcorenoc_wal is kept but nothing streams")
    assert check({**receiver, "wal_status": "lost"})[0] == "warn"
    assert check(archive_mode="on") == ("ok", "WAL is kept (archive_command).")
    failing = {"last_archived_at": 10.0, "last_failed_at": 20.0}
    assert check(receiver, archive_mode="on", archiver=failing)[0] == "warn"
    assert availdb.archive(None, "gone")["state"] == "unknown"


def test_a_wal_receiver_is_no_standby_to_fail_over_to() -> None:
    """The backup's `pg_receivewal` streams from the primary as a standby does, but a failover
    cannot go to it: two hosts and only a receiver is a pair with nowhere to go (#540)."""
    receiver = {"name": "netcorenoc-backup", "sync_state": "async", "replays": False}
    standby = {"name": "pg2", "sync_state": "sync", "replays": True}
    hosts = {"hosts": ["pg1:5432", "pg2:5432"]}
    alone = availdb.failover(hosts, {"replicas": [receiver], "monitor": True}, None, 0.0)
    assert alone["state"] == "warn" and "no standby is streaming" in alone["detail"]
    paired = availdb.failover(hosts, {"replicas": [receiver, standby], "monitor": True}, None, 0.0)
    assert paired == {**paired, "state": "ok", "detail": "1 standby(s) streaming, 1 synchronous."}


def test_an_instant_is_epoch_seconds_or_iso_with_its_offset() -> None:
    assert cli.parse_instant("1765335600") == 1765335600.0
    assert cli.parse_instant("2026-12-10T03:00:00+00:00") == 1796871600.0
    assert cli.parse_instant("2026-12-10T03:00:00Z") == 1796871600.0
    with pytest.raises(ValueError, match="no time zone"):
        cli.parse_instant("2026-12-10T03:00:00")


async def test_the_backup_service_records_beside_the_running_appliance(
    store: Store, db_url: str
) -> None:
    settings = Settings(database_url=db_url)
    now = time.time()
    run_id = await cli.record(
        settings,
        kind="base_backup",
        tool="pg_basebackup",
        started_at=now - 300,
        finished_at=now - 10,
        ok=True,
        size=42,
        detail="incremental " + "x" * 3000,
    )
    async with store.reading():
        runs = await store.backup_runs(5)
    assert [(r["id"], r["kind"], r["recorded_by"]) for r in runs] == [
        (run_id, "base_backup", "cli")
    ]
    assert len(runs[0]["detail"]) == 2000


async def test_a_key_kept_apart_is_checked_by_its_identifier_never_its_value(
    store: Store, db_url: str, tmp_path: Path
) -> None:
    from conftest import TEST_KEY

    async with store.lock:
        await store.check_vault()
        await store.commit()
    settings = Settings(database_url=db_url)
    right = _key_file(tmp_path, TEST_KEY)
    wrong = _key_file(tmp_path, b"another key of thirty-two bytes!", "wrong.key")
    garbage = tmp_path / "garbage.key"
    garbage.write_text("not base64 at all!", encoding="ascii")
    secret_text = base64.b64encode(TEST_KEY).decode()

    ok, message = await cli.check_key(settings, right, "secret")
    assert ok and "holds this database's secret key" in message
    refused, why = await cli.check_key(settings, wrong, "secret")
    assert not refused and "NOT" in why
    unreadable, reason = await cli.check_key(settings, garbage, "secret")
    assert not unreadable and "not a readable base64 key file" in reason
    rotating = tmp_path / "rotating.key"  # ADR #544: the new key first, this database's second
    rotating.write_text(f"{base64.b64encode(b'n' * 32).decode()}\n{secret_text}\n", "ascii")
    held, said_held = await cli.check_key(settings, rotating, "secret")
    assert held and "holds this database's secret key" in said_held
    nothing, said = await cli.check_key(settings, right, "secrets")  # no credential sealed yet
    assert not nothing and "no device credential is sealed yet" in said
    secret = base64.b64encode(TEST_KEY).decode()
    for text in (message, why, reason, said, said_held):
        assert secret not in text and TEST_KEY.decode() not in text
    async with store.reading():
        runs = await store.backup_runs(10)
    assert [(r["kind"], r["ok"]) for r in runs] == [
        ("key_check", False),
        ("key_check", True),
        ("key_check", False),
        ("key_check", False),
        ("key_check", True),
    ]


async def test_the_schema_explains_the_records_and_bounds_a_silence_alert(
    store: Store, db_url: str
) -> None:
    raw = await walls.owner(db_url)
    try:
        comment = await raw.fetchval("SELECT obj_description('backup_run'::regclass, 'pg_class')")
        with pytest.raises(asyncpg.exceptions.CheckViolationError):
            await raw.execute("UPDATE broker SET silence_alert_s = 60")
    finally:
        await raw.close()
    assert comment and "append-only" in comment


async def test_the_cluster_is_shown_and_a_hand_over_needs_a_waiting_standby_and_a_step_up(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR #542: Settings → Availability names this process and the other; *Hand over to the
    standby* stops this leader — never with no standby waiting, never without a step-up."""
    from netcorenoc.api.settings import availability as api
    from netcorenoc.engine.operate import takeover

    stopped: list[bool] = []
    monkeypatch.setattr(api, "_stop_this_process", lambda: stopped.append(True))
    app, _watch = await _env(store)
    admin = await authutil.client_as(app, "admin")
    step = {"stepup": {"username": "adm", "password": authutil.PW, "otp": authutil.OTP}}
    try:
        cluster = (await admin.get("/api/availability")).json()["cluster"]
        assert cluster["this"] == takeover.INSTANCE and cluster["led_since"] is not None
        assert cluster["standby_waiting"] is False and cluster["handoff_waiting"] == 0
        refused = await admin.post("/api/availability/handover", json=step)
        assert refused.status_code == 409 and "only stop" in refused.json()["detail"]
        async with store.lock:
            await store.report_instance("netcorenoc-1", "standby", time.time(), "0.30.0")
            await store.commit()
        cluster = (await admin.get("/api/availability")).json()["cluster"]
        assert cluster["standby_waiting"] is True
        assert [i["name"] for i in cluster["instances"]] == ["netcorenoc-1"]
        assert (await admin.post("/api/availability/handover", json={})).status_code == 422
        wrong = {"stepup": {**step["stepup"], "password": "not-the-password!"}}
        assert (await admin.post("/api/availability/handover", json=wrong)).status_code == 403
        await asyncio.sleep(1.2)
        assert stopped == [], "a refused step-up stops nothing"
        done = await admin.post("/api/availability/handover", json=step)
        assert done.status_code == 200 and done.json() == {"stopping": takeover.INSTANCE}
        await asyncio.sleep(1.2)  # after the answer has gone
        assert stopped == [True]
        viewer = await authutil.client_as(app, "viewer")
        try:
            assert (await viewer.post("/api/availability/handover", json=step)).status_code == 403
        finally:
            await viewer.aclose()
    finally:
        await admin.aclose()
    rows = [r for r in await store.list_audit(20) if r["action"] == "instance.handover"]
    assert sorted(r["outcome"] for r in rows) == ["denied", "ok"]  # newest first or not
    ok = next(r for r in rows if r["outcome"] == "ok")
    assert json.loads(ok["details"])["standby"] == ["netcorenoc-1"]
    assert authutil.PW not in str(rows)


async def test_the_pods_size_needs_kubernetes_a_step_up_and_both_values(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR #542: the size every appliance pod is resized to in place — refused off Kubernetes
    before any step-up, bounded, audited with the size before and after, and cleared by neither."""
    from kubefake import FakeApi, kube, pod
    from netcorenoc.engine.operate import pods, takeover

    monkeypatch.setattr(takeover, "INSTANCE", "netcorenoc-0")
    step = {"stepup": {"username": "adm", "password": authutil.PW, "otp": authutil.OTP}}
    size = {"cpu_m": 2000, "memory_mib": 4096, **step}
    app, _watch = await _env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        shown = (await admin.get("/api/availability")).json()["cluster"]["resources"]
        assert shown["available"] is False and shown["saved"] is None
        off = await admin.post("/api/availability/resources", json=size)
        assert off.status_code == 409 and "container runtime" in off.json()["detail"]
    finally:
        await admin.aclose()
    api = FakeApi(pod("netcorenoc-0"))
    queue: asyncio.Queue[QueueItem] = asyncio.Queue()
    engine = Engine(store, queue)
    await engine.start()
    keeper = pods.Pods(store, kube(api, tmp_path / "sa"))
    app = create_app(engine, rate_capacity=100000.0, pods=keeper)
    admin = await authutil.client_as(app, "admin")
    try:
        for wrong in (
            {"cpu_m": 2000, **step},
            {"cpu_m": 100, "memory_mib": 4096, **step},
            {"cpu_m": 2000, "memory_mib": 999_999, **step},
            {"cpu_m": 2000, "memory_mib": 4096},
        ):
            assert (await admin.post("/api/availability/resources", json=wrong)).status_code == 422
        bad = {**size, "stepup": {**step["stepup"], "password": "not-the-password!"}}
        assert (await admin.post("/api/availability/resources", json=bad)).status_code == 403
        patches = [r for r in api.requests if r.method == "PATCH"]
        assert not patches, "a refused step-up resizes nothing"
        done = await admin.post("/api/availability/resources", json=size)
        assert done.status_code == 200
        shown = done.json()["resources"]
        assert shown["saved"]["cpu_m"] == 2000 and shown["saved"]["set_by"] == "adm"
        assert shown["pods"][0]["spec"] == {"cpu_m": 2000, "memory_mib": 4096}
        assert [r.method for r in api.requests][-1] == "PATCH"
        cleared = await admin.post("/api/availability/resources", json=step)
        assert cleared.status_code == 200 and cleared.json()["resources"]["saved"] is None
        viewer = await authutil.client_as(app, "viewer")
        try:
            assert (await viewer.post("/api/availability/resources", json=size)).status_code == 403
        finally:
            await viewer.aclose()
    finally:
        await admin.aclose()
    async with store.reading():
        assert await store.get_meta(pods.META_KEY) is None
    rows = [r for r in await store.list_audit(30) if r["action"] == "instance.resize"]
    details: dict[str, list[dict[str, Any]]] = {"ok": [], "denied": []}
    for r in rows:
        details[r["outcome"]].append(json.loads(r["details"]))
    assert len(details["denied"]) == 1
    changes = [(d["before"], d["after"]) for d in details["ok"]]
    assert (None, {"cpu_m": 2000, "memory_mib": 4096}) in changes
    assert ({"cpu_m": 2000, "memory_mib": 4096}, None) in changes
    assert authutil.PW not in str(rows)

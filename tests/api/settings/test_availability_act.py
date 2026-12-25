"""Settings → System → Availability: where it runs, and a check's button (ADR #556).

`POST /api/availability/act` takes a backup now, or rehearses a restore. On Docker Compose the
appliance holds no Docker socket and no superuser: it asks the backup service, once per kind, in
``backup_request``. On Kubernetes it creates CloudNativePG's own ``Backup``. On a host, a systemd
timer runs the backup and nothing waits for a request, so it says which command to run.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import asyncpg
import pytest

from kubefake import NAMESPACE, FakeApi, kube, pod
from netcorenoc.api import create_app
from netcorenoc.engine.operate import availdb, pods, takeover, topology
from netcorenoc.engine.operate.availability import Availability
from netcorenoc.ingest.wire.receiver import QueueItem
from netcorenoc.main import Engine
from netcorenoc.store import Store

import authutil

CLUSTER = f"/apis/postgresql.cnpg.io/v1/namespaces/{NAMESPACE}/clusters/noc-db"
STORE = f"/apis/barmancloud.cnpg.io/v1/namespaces/{NAMESPACE}/objectstores/noc-db-backup"
BACKUPS = f"/apis/postgresql.cnpg.io/v1/namespaces/{NAMESPACE}/backups"


async def _app(store: Store, **kwargs: Any) -> Any:
    queue: asyncio.Queue[QueueItem] = asyncio.Queue()
    engine = Engine(store, queue)
    await engine.start()
    await authutil.make_users(store)
    watch = Availability(engine, database=kwargs.pop("database", None))
    return create_app(engine, rate_capacity=100000.0, availability=watch, **kwargs)


async def test_on_compose_a_button_asks_the_backup_service_once(
    store: Store, db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(topology, "platform", lambda: "containers")
    app = await _app(store)
    admin = await authutil.client_as(app, "admin")
    try:
        body = (await admin.get("/api/availability")).json()
        assert body["topology"]["platform"] == "containers" and body["requests"] == {}
        # What traps are committed with: the server's setting, as the writer has it — not the
        # reader pool's own "off" (CI's server runs with "off" too, so it is read, not assumed).
        conn = await asyncpg.connect(db_url)
        try:
            server = await conn.fetchval("SHOW synchronous_commit")
        finally:
            await conn.close()
        assert body["database"]["server"]["synchronous_commit"] == server
        fixes = {c["key"]: c.get("fix") for c in body["checks"]}
        assert fixes["backup"] == {"label": "Back up now", "act": "backup"}
        assert fixes["drill"] == {"label": "Rehearse a restore", "act": "drill"}
        first = await admin.post("/api/availability/act", json={"act": "backup"})
        assert first.status_code == 200
        assert first.json() == {"act": "backup", "where": "containers", "asked": True}
        again = await admin.post("/api/availability/act", json={"act": "backup"})
        assert again.json()["asked"] is False, "asking twice while it waits is asking once"
        assert (await admin.post("/api/availability/act", json={"act": "drill"})).json()["asked"]
        for wrong in ({"act": "restore"}, {"act": "backup", "extra": 1}, {}):
            assert (await admin.post("/api/availability/act", json=wrong)).status_code == 422
        requests = (await admin.get("/api/availability")).json()["requests"]
        assert set(requests) == {"backup", "restore_drill"}
        assert (
            requests["backup"]["requested_by"] == "adm" and requests["backup"]["taken_at"] is None
        )
        viewer = await authutil.client_as(app, "viewer")
        try:
            denied = await viewer.post("/api/availability/act", json={"act": "backup"})
            assert denied.status_code == 403
        finally:
            await viewer.aclose()
    finally:
        await admin.aclose()
    # The backup service takes the oldest request, once; a new one may follow a taken one.
    conn = await asyncpg.connect(db_url)
    try:
        taken = [await conn.fetchval("SELECT netcorenoc.take_backup_request()") for _ in range(3)]
        assert taken == ["backup", "restore_drill", None]
    finally:
        await conn.close()
    async with store.lock:
        assert await store.request_backup("backup", "adm", 4_102_444_800.0) is True
        await store.commit()
    async with store.reading():
        waiting = await store.backup_requests()
    assert waiting["backup"]["taken_at"] is None
    assert waiting["restore_drill"]["taken_at"] is not None
    rows = [r for r in await store.list_audit(20) if r["action"] == "backup.request"]
    assert sorted(json.loads(r["details"])["new"] for r in rows) == [False, True, True]


async def test_on_a_host_the_button_names_the_command(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(topology, "platform", lambda: "host")
    app = await _app(store)
    admin = await authutil.client_as(app, "admin")
    try:
        refused = await admin.post("/api/availability/act", json={"act": "backup"})
        assert refused.status_code == 409
        assert "systemctl start netcorenoc-backup.service" in refused.json()["detail"]
    finally:
        await admin.aclose()
    async with store.reading():
        assert await store.backup_requests() == {}


def _release() -> FakeApi:
    leader = pod("noc-0")
    leader["metadata"]["labels"] = {
        "app.kubernetes.io/name": "netcorenoc",
        "app.kubernetes.io/instance": "noc",
        "app.kubernetes.io/component": "appliance",
        "netcorenoc-role": "leader",
    }
    api = FakeApi(leader)
    plugin = {"name": availdb.PLUGIN, "isWALArchiver": True}
    api.objects[CLUSTER] = {
        "spec": {"plugins": [{**plugin, "parameters": {"barmanObjectName": "noc-db-backup"}}]},
        "status": {"phase": availdb.HEALTHY, "instances": 1, "readyInstances": 1},
    }
    api.objects[STORE] = {"status": {}}
    return api


async def test_on_kubernetes_the_button_creates_the_operator_s_backup(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(takeover, "INSTANCE", "noc-0")
    api = _release()
    client = kube(api, tmp_path / "sa")
    app = await _app(
        store, pods=pods.Pods(store, client), database=availdb.CloudNativePG(client, "noc-db")
    )
    admin = await authutil.client_as(app, "admin")
    try:
        body = (await admin.get("/api/availability")).json()
        assert body["topology"]["platform"] == "kubernetes"
        assert [p["name"] for p in body["topology"]["pods"]] == ["noc-0"]
        drill = await admin.post("/api/availability/act", json={"act": "drill"})
        assert drill.status_code == 409 and "restore-drill" in drill.json()["detail"]
        done = await admin.post("/api/availability/act", json={"act": "backup"})
        assert done.status_code == 200 and done.json()["backup"] == "noc-db-now-x0"
        path, made = api.created[0]
        assert path == BACKUPS and made["spec"]["cluster"] == {"name": "noc-db"}
        assert made["spec"]["method"] == "plugin"
        assert made["metadata"]["labels"] == {"app.kubernetes.io/managed-by": "netcorenoc"}
        api.forbidden.add("backups")
        refused = await admin.post("/api/availability/act", json={"act": "backup"})
        assert refused.status_code == 502 and "forbidden" in refused.json()["detail"]
    finally:
        await admin.aclose()
    async with store.reading():
        assert await store.backup_requests() == {}, "Kubernetes asks the operator, not the table"


async def test_without_backups_off_the_cluster_the_button_says_how_to_send_them(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(takeover, "INSTANCE", "noc-0")
    api = _release()
    api.objects[CLUSTER]["spec"]["plugins"] = []
    client = kube(api, tmp_path / "sa")
    app = await _app(
        store, pods=pods.Pods(store, client), database=availdb.CloudNativePG(client, "noc-db")
    )
    admin = await authutil.client_as(app, "admin")
    try:
        body = (await admin.get("/api/availability")).json()
        backup = next(c for c in body["checks"] if c["key"] == "backup")
        assert backup["fix"]["copy"] == "sudo netcorenoc reconfigure --backup s3"
        refused = await admin.post("/api/availability/act", json={"act": "backup"})
        assert refused.status_code == 409 and "--backup s3" in refused.json()["detail"]
    finally:
        await admin.aclose()
    assert not api.created

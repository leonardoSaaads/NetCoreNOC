"""Availability: what would stop traps being classified, and whether this could be recovered.

ADR #540, phase 1 of `docs/plans/high-availability.md`. Settings → System → Availability reads
`GET /api/availability`; each broker's page reads its own part. What an admin may do here:

* **Thresholds** — the disk and spool percentages, the backup and restore-drill ages, the outside
  monitor's silence. ``config.write``, audited with the values before and after. ``0`` turns one
  check off, and is shown as off, never as healthy.
* **Record a backup, a restore drill or a key check** run outside the appliance (a sidecar, a
  timer, a person on a fresh host). The record is append-only (`backup_run`); it is how the
  overdue warnings learn that a backup happened. The CLI (`netcorenoc availability record`) does
  the same without an HTTP session, for the backup service itself.
* **A broker's silence alert** — warn when its network has sent nothing for this long. The
  broker's page is where its intake is chosen, so it is also where its silence is watched.

* **Hand over to the standby** (ADR #542) — after a step-up, and only while a standby is waiting:
  this process stops as it would on ``SIGTERM``; the standby takes the schema's lock, and the
  orchestrator starts this one again, as the standby now. Never *force*: with no standby waiting
  it is refused, because it would only stop the appliance.
* **Back up now, rehearse a restore** (ADR #556) — a check's button: on Kubernetes a
  CloudNativePG ``Backup`` is created; on Docker Compose a request is left for the backup service,
  which takes it within half a minute (`take_backup_request()`). ``config.write``, audited.
* **Where it runs** (ADR #556) — the cluster, its nodes and the release's pods, or the containers,
  drawn on the screen (`engine/operate/topology.py`); each check that is not OK carries its fix
  (`engine/operate/availfix.py`).
* **The pods' size** (ADR #542), on Kubernetes only — after a step-up, a CPU and memory size the
  leader keeps every appliance pod at, resized in place (`engine/operate/keeper.py`); neither
  value clears it. Audited with the size before and after.

All of it is ``config.read``/``config.write``, admin-only like every appliance setting: it names
the database's hosts, the backup tools and where outside monitors call from.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import signal
import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.core import stepup_gate
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.models import (
    AvailabilityActIn,
    AvailabilityThresholdsIn,
    BackupRecordIn,
    BrokerAvailabilityIn,
    PodSizeIn,
)
from netcorenoc.api.models.noc import StepUpOnly
from netcorenoc.crosscutting.identity import auth
from netcorenoc.crosscutting.process.kube import KubeError
from netcorenoc.engine.operate import availability as checks
from netcorenoc.engine.operate import availfix, takeover, topology
from netcorenoc.engine.operate import pods as keeper

#: A screen read within this long of the last refresh is served from it.
FRESH_S = 10.0
#: ADR #542: a standby seen within this long is waiting (it reports every `REPORT_EVERY_S`).
WAITING_S = 3 * takeover.REPORT_EVERY_S
#: ADR #542: how long a saved size waits for the pods to be resized before it answers.
APPLY_WAIT_S = 15.0
#: ADR #556: the request's kind for each act a check's button asks for.
ACTS = {"backup": "backup", "drill": "restore_drill"}
BACKUP_PLUGIN = {
    "method": "plugin",
    "pluginConfiguration": {"name": "barman-cloud.cloudnative-pg.io"},
}


def _stop_this_process() -> None:
    """What `docker stop` or the kubelet would do: the graceful stop (`main._stopper`)."""
    os.kill(os.getpid(), signal.SIGTERM)


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the availability routes on `app`."""
    store, security, guarded, watch = ctx.store, ctx.security, ctx.guarded, ctx.availability
    pods = ctx.pods
    audit_row, write_txn = ctx.perimeter.audit_row, ctx.write_txn
    route = DeclaredRoutes(app)

    async def _fresh() -> dict[str, Any]:
        if time.time() - watch.refreshed_at > FRESH_S or not watch.last:
            return await watch.refresh()
        return watch.last

    async def _cluster() -> dict[str, Any]:
        """ADR #542: this process and every other on the schema, and what waits to be drained."""
        async with store.reading():
            instances = await store.instances()
            waiting = await store.handoff_waiting()
            size = await keeper.saved(store)
        return {
            "this": takeover.INSTANCE,
            "led_since": store.led_since,
            "instances": instances,
            "standby_waiting": any(
                i["role"] == "standby" and i["seen_s"] < WAITING_S for i in instances
            ),
            "handoff_waiting": waiting,
            "resources": pods.status(size),
        }

    def _where() -> str:
        return "kubernetes" if pods.kube is not None else topology.platform()

    async def _topology(snapshot: dict[str, Any], cluster: dict[str, Any]) -> dict[str, Any]:
        """ADR #556: where the appliance runs, for the screen's picture."""
        database = snapshot.get("database") or {}
        role = database.get("server")
        if pods.kube is not None:
            cnpg = (database.get("cluster") or {}).get("cluster")
            failover = database.get("failover") or {}
            return await topology.cluster_view(pods.kube, takeover.INSTANCE, cnpg, failover, role)
        return topology.container_view(
            me=takeover.INSTANCE,
            instances=cluster["instances"],
            failover=database.get("failover") or {},
            role=role,
            where=topology.platform(),
            led_since=store.led_since,
        )

    def _fixed(snapshot: dict[str, Any], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        cnpg = (snapshot.get("database") or {}).get("cluster") or {}
        if pods.kube is None:
            return availfix.attach(rows, _where(), True)
        if not cnpg:  # the database is outside the cluster: its provider backs it up
            pod = f"-n {pods.kube.namespace} {takeover.INSTANCE}"
            return availfix.attach(rows, availfix.MANAGED, False, pod)
        return availfix.attach(rows, _where(), bool(cnpg.get("backup")))

    @route.get("/api/availability", dependencies=guarded)
    async def get_availability() -> dict[str, Any]:
        """Every check with its state and its fix, the thresholds, the database's failover and
        role, the backups and drills recorded and asked for, the outside probes seen and each
        broker's intake; the appliance's own instances (ADR #542); and where it runs (ADR #556)."""
        snapshot, cluster = await _fresh(), await _cluster()
        async with store.reading():
            asked = await store.backup_requests()
        return {
            **snapshot,
            "checks": _fixed(snapshot, snapshot["checks"]),
            "cluster": cluster,
            "topology": await _topology(snapshot, cluster),
            "requests": asked,
        }

    @route.post("/api/availability/act")
    async def act(
        body: AvailabilityActIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """A check's button (ADR #556): take a backup now, or rehearse a restore."""
        kind, where = ACTS[body.act], _where()
        snapshot = await _fresh()
        cnpg = (snapshot.get("database") or {}).get("cluster") or {}
        details: dict[str, Any] = {"act": body.act, "where": where}
        if where == "kubernetes":
            if body.act != "backup":
                raise HTTPException(
                    status_code=409,
                    detail="on Kubernetes a restore is rehearsed from the server: "
                    "sudo netcorenoc restore-drill",
                )
            if not cnpg.get("backup") or pods.kube is None:
                raise HTTPException(
                    status_code=409,
                    detail="no backup leaves this cluster: sudo netcorenoc reconfigure --backup s3",
                )
            document = {
                "apiVersion": "postgresql.cnpg.io/v1",
                "kind": "Backup",
                "metadata": {
                    "generateName": f"{cnpg['cluster']}-now-",
                    "labels": {"app.kubernetes.io/managed-by": "netcorenoc"},
                },
                "spec": {"cluster": {"name": cnpg["cluster"]}, **BACKUP_PLUGIN},
            }
            try:
                made = await pods.kube.create("postgresql.cnpg.io/v1", "backups", document)
            except KubeError as exc:
                raise HTTPException(status_code=502, detail=f"the cluster refused: {exc}") from exc
            details["backup"] = str((made.get("metadata") or {}).get("name") or "")
            waiting = True
        elif where == "host":
            # A systemd timer runs the backup there, once: no service waits for a request.
            raise HTTPException(
                status_code=409,
                detail="on this host it starts from the server: "
                + (
                    "sudo systemctl start netcorenoc-backup.service"
                    if body.act == "backup"
                    else "sudo netcorenoc restore-drill"
                ),
            )
        else:
            async with write_txn():
                waiting = await store.request_backup(kind, principal.actor, time.time())
        async with write_txn():
            await audit_row(
                request,
                principal,
                "backup.request",
                "ok",
                object_type="backup_request",
                object_id=kind,
                details={**details, "new": waiting},
            )
        watch.refreshed_at = 0.0
        return {"act": body.act, "where": where, "asked": waiting, **details}

    @route.post("/api/availability/thresholds")
    async def set_thresholds(
        body: AvailabilityThresholdsIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        changes = body.model_dump(exclude_none=True)
        if not changes:
            raise HTTPException(status_code=422, detail="no threshold to change")
        async with write_txn():
            before = await checks.thresholds(store)
            after = await checks.save_thresholds(store, changes)
            await audit_row(
                request,
                principal,
                "availability.change",
                "ok",
                object_type="config",
                object_id="thresholds",
                details={"before": {k: before[k] for k in changes}, "after": changes},
            )
        watch.refreshed_at = 0.0  # the next read applies them
        return {"thresholds": after}

    @route.post("/api/availability/records")
    async def record_run(
        body: BackupRecordIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        now = time.time()
        if body.finished_at > now + 300:
            raise HTTPException(status_code=422, detail="finished_at is in the future")
        async with write_txn():
            run_id = await store.record_backup_run(
                kind=body.kind,
                tool=body.tool,
                started_at=body.started_at,
                finished_at=body.finished_at,
                ok=body.ok,
                size=body.bytes,
                detail=body.detail.strip(),
                recorded_by=principal.actor,
                recorded_at=now,
            )
            await audit_row(
                request,
                principal,
                "backup.record",
                "ok",
                object_type="backup_run",
                object_id=str(run_id),
                details={"kind": body.kind, "tool": body.tool, "ok": body.ok},
            )
        watch.refreshed_at = 0.0
        return {"id": run_id}

    @route.post("/api/availability/handover")
    async def hand_over(
        body: StepUpOnly, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Stop this leader so that its standby leads (ADR #542), after a step-up."""
        cluster = await _cluster()
        if not cluster["standby_waiting"]:
            raise HTTPException(
                status_code=409,
                detail="no standby is waiting: handing over would only stop the appliance",
            )
        outcome = await stepup_gate.confirm(
            ctx,
            request,
            principal,
            body.stepup,
            action="instance.handover",
            object_type="instance",
            object_id=takeover.INSTANCE,
        )
        async with write_txn():
            await audit_row(
                request,
                principal,
                "instance.handover",
                "ok",
                object_type="instance",
                object_id=takeover.INSTANCE,
                details={
                    "standby": [i["name"] for i in cluster["instances"] if i["role"] == "standby"],
                    **outcome.audit(),
                },
            )
        asyncio.get_running_loop().call_later(1.0, _stop_this_process)  # after the answer
        return {"stopping": takeover.INSTANCE}

    @route.post("/api/availability/resources")
    async def set_pod_size(
        body: PodSizeIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Save the size the leader keeps every appliance pod at (ADR #542), after a step-up."""
        if pods.kube is None:
            raise HTTPException(
                status_code=409,
                detail="not running on Kubernetes: the container runtime sets these limits",
            )
        want = None if body.cpu_m is None else {"cpu_m": body.cpu_m, "memory_mib": body.memory_mib}
        outcome = await stepup_gate.confirm(
            ctx,
            request,
            principal,
            body.stepup,
            action="instance.resize",
            object_type="config",
            object_id=keeper.META_KEY,
        )
        async with write_txn():
            before = await keeper.saved(store)
            if want is None:
                await store.del_meta(keeper.META_KEY)
            else:
                doc = {**want, "set_by": principal.actor, "set_at": time.time()}
                await store.set_meta(keeper.META_KEY, json.dumps(doc))
            await audit_row(
                request,
                principal,
                "instance.resize",
                "ok",
                object_type="config",
                object_id=keeper.META_KEY,
                details={
                    "before": before and {k: before[k] for k in ("cpu_m", "memory_mib")},
                    "after": want,
                    **outcome.audit(),
                },
            )
        with contextlib.suppress(TimeoutError):  # now, rather than at the leader's next pass
            async with asyncio.timeout(APPLY_WAIT_S):
                await pods.apply()
        return {"resources": (await _cluster())["resources"]}

    @route.get("/api/brokers/{broker_id}/availability", dependencies=guarded)
    async def get_broker_availability(broker_id: int) -> dict[str, Any]:
        """One broker's intake and silence, its checks, and the appliance's checks beside them:
        a broker is only as available as the appliance that classifies its traps."""
        snapshot = await _fresh()
        broker = next((b for b in snapshot["brokers"] if int(b["id"]) == broker_id), None)
        if broker is None:
            async with store.reading():
                if await store.broker(broker_id) is None:
                    raise HTTPException(status_code=404, detail="no such broker")
            snapshot = await watch.refresh()  # created since the last refresh
            broker = next(b for b in snapshot["brokers"] if int(b["id"]) == broker_id)
        rows = _fixed(snapshot, snapshot["checks"])
        own = [c for c in rows if c["key"] == f"broker:{broker_id}"]
        shared = [c for c in rows if not c["key"].startswith("broker:")]
        return {"broker": broker, "checks": own, "appliance": shared, "at": snapshot["at"]}

    @route.post("/api/brokers/{broker_id}/availability")
    async def set_broker_availability(
        broker_id: int,
        body: BrokerAvailabilityIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        async with write_txn():
            broker = await store.broker(broker_id)
            if broker is None:
                raise HTTPException(status_code=404, detail="no such broker")
            await store.set_broker_silence(broker_id, body.silence_alert_s, time.time())
            await audit_row(
                request,
                principal,
                "availability.change",
                "ok",
                object_type="broker",
                object_id=str(broker_id),
                details={"silence_alert_s": body.silence_alert_s},
            )
        watch.refreshed_at = 0.0
        return {"id": broker_id, "silence_alert_s": body.silence_alert_s}

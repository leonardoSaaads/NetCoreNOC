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
    AvailabilityThresholdsIn,
    BackupRecordIn,
    BrokerAvailabilityIn,
    PodSizeIn,
)
from netcorenoc.api.models.noc import StepUpOnly
from netcorenoc.crosscutting import auth
from netcorenoc.engine.operate import availability as checks
from netcorenoc.engine.operate import pods as keeper
from netcorenoc.engine.operate import takeover

#: A screen read within this long of the last refresh is served from it.
FRESH_S = 10.0
#: ADR #542: a standby seen within this long is waiting (it reports every `REPORT_EVERY_S`).
WAITING_S = 3 * takeover.REPORT_EVERY_S
#: ADR #542: how long a saved size waits for the pods to be resized before it answers.
APPLY_WAIT_S = 15.0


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

    @route.get("/api/availability", dependencies=guarded)
    async def get_availability() -> dict[str, Any]:
        """Every check with its state, the thresholds, the database's failover and role, the
        backups and drills recorded, the outside probes seen and each broker's intake; and the
        appliance's own instances (ADR #542)."""
        return {**await _fresh(), "cluster": await _cluster()}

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
        own = [c for c in snapshot["checks"] if c["key"] == f"broker:{broker_id}"]
        shared = [c for c in snapshot["checks"] if not c["key"].startswith("broker:")]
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

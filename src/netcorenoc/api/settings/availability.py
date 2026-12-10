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

All of it is ``config.read``/``config.write``, admin-only like every appliance setting: it names
the database's hosts, the backup tools and where outside monitors call from.
"""

from __future__ import annotations

import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.models import AvailabilityThresholdsIn, BackupRecordIn, BrokerAvailabilityIn
from netcorenoc.crosscutting import auth
from netcorenoc.engine.operate import availability as checks

#: A screen read within this long of the last refresh is served from it.
FRESH_S = 10.0


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the availability routes on `app`."""
    store, security, guarded, watch = ctx.store, ctx.security, ctx.guarded, ctx.availability
    audit_row, write_txn = ctx.perimeter.audit_row, ctx.write_txn
    route = DeclaredRoutes(app)

    async def _fresh() -> dict[str, Any]:
        if time.time() - watch.refreshed_at > FRESH_S or not watch.last:
            return await watch.refresh()
        return watch.last

    @route.get("/api/availability", dependencies=guarded)
    async def get_availability() -> dict[str, Any]:
        """Every check with its state, the thresholds, the database's failover and role, the
        backups and drills recorded, the outside probes seen and each broker's intake."""
        return await _fresh()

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

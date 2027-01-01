"""NOC → Customers → Circuits → Service level: a customer's month, beside its contract (ADR #587).

**Off until somebody turns it on for a customer, and never the point of the console**: it adds up
what people recorded of the circuits' outages, and says what it cannot know. Nothing is sent to
anybody; a person reads it, corrects it and exports it.

Reading and writing are `cases.work`, a person's or an integration's, and the customer must be in
the caller's scope. **Not an agent's**: what a contract asks, and what the customer is told of it,
is no agent's to read or to settle.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import time
from collections.abc import Mapping
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.customers.customer_view import editor_of, visible_customer
from netcorenoc.api.models.sla import OutageChangeIn, OutageIn, SlaIn
from netcorenoc.crosscutting import shaping
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.noc import outage, sla
from netcorenoc.engine.noc.sla import SlaError
from netcorenoc.store import Store

OFF = "this customer's service level is off"
NO_OUTAGE = "no such outage"


def _bad(exc: Exception) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


def _fresh(sent: int | None, row: Mapping[str, Any] | None) -> None:
    current = 0 if row is None else int(row["version"])
    if sent is not None and sent != current:
        raise HTTPException(status_code=409, detail="it changed since you read it: read it again")


def outage_view(row: Mapping[str, Any], zone: ZoneInfo, role: str | None) -> dict[str, Any]:
    """An outage for both readers: as moments, and as the customer's clock says them."""
    return {
        "id": row["id"],
        "customer_id": row["organization_id"],
        "circuit_id": row["circuit_id"],
        "designation": row["designation"],
        "case": row["situation_id"],
        "began_at": row["began_at"],
        "ended_at": row["ended_at"],
        "began": outage.written(row["began_at"], zone),
        "ended": outage.written(row["ended_at"], zone),
        "zone": zone.key,
        "follows": row["follows"],
        "counts": row["counts"],
        "less_minutes": round(float(row["less_s"]) / 60.0, 2),
        "reason": row["reason"],
        "reason_label": outage.REASONS.get(str(row["reason"]), ""),
        "note": row["note"],
        "version": row["version"],
        "updated_at": row["updated_at"],
        "updated_by": row["updated_by"] if shaping.sees_people(role) else "someone",
    }


async def case_circuits(
    store: Store, sid: int, scope: shaping.Scope, role: str | None
) -> dict[str, Any] | None:
    """The circuits a case put down, as its page shows them, in reading; None when none of its
    customers that the reader may see has its service level on."""
    kept = [c for c in await store.noc_sla_customers(sid) if scope.allows_org(int(c["id"]))]
    if not kept:
        return None
    zones = {int(c["id"]): sla.zone_of(str(c["zone"])) for c in kept}
    return {
        "customers": [{"id": c["id"], "name": c["name"]} for c in kept],
        "outages": [
            outage_view(row, zones[int(row["organization_id"])], role)
            for row in await store.noc_case_outages(sid, zones)
        ],
        "reasons": outage.REASONS,
    }


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the service level's routes on `app`."""
    store, security = ctx.store, ctx.security
    route = DeclaredRoutes(app)

    async def keeper(request: Request, principal: auth.Principal, customer_id: int) -> None:
        """Whoever may read and write it, or the refusal."""
        await visible_customer(ctx, principal, customer_id)
        (await editor_of(ctx, request, principal)).require_book()

    async def audited(
        request: Request, principal: auth.Principal, action: str, customer_id: int, **details: Any
    ) -> None:
        await ctx.perimeter.audit_row(
            request,
            principal,
            action,
            "ok",
            object_type="organization",
            object_id=str(customer_id),
            details=details,
        )

    async def kept(customer_id: int) -> dict[str, Any]:
        row = await store.noc_sla(customer_id)
        if row is None or not row["enabled"]:
            raise HTTPException(status_code=409, detail=OFF)
        return row

    async def answer(
        customer_id: int, month: str, role: str | None, *, every: bool = False
    ) -> dict[str, Any]:
        """The settings, and the month when it is on."""
        now = time.time()
        async with store.reading():
            row = await store.noc_sla(customer_id)
            out: dict[str, Any] = {
                "enabled": False,
                "zone": "UTC",
                "begins": "alarm",
                "since": None,
                "version": 0,
                **{k: v for k, v in (row or {}).items() if not k.startswith("updated")},
                "goals": json.loads(str(row["goals"])) if row else [],
                "measures": {k: m._asdict() for k, m in sla.MEASURES.items()},
                "months": sla.MONTHS,
                "reasons": outage.REASONS,
                "report": None,
                "outages": [],
                "gaps": [],
            }
            if not out["enabled"]:
                return out
            try:
                zone = sla.zone_of(str(out["zone"]))
                goals = sla.goals_of(out["goals"])
                month = month or f"{dt.datetime.fromtimestamp(now, zone):%Y-%m}"
                span = sla.window(month, zone, now)
            except SlaError as exc:
                raise _bad(exc) from exc
            if span.start > now:
                raise HTTPException(status_code=400, detail="month: it has not begun")
            first = sla.window(month, zone, now, max([g.months for g in goals], default=1))
            rows = await store.noc_outages(customer_id, first.start, span.end)
            circuits = await store.noc_circuits_measured(customer_id)
            gaps = await store.ingest_gaps_between(span.start, span.end)
        # Beside the loop: half a second for five thousand circuits and ten goals of a year.
        out["report"] = await asyncio.to_thread(
            sla.report,
            circuits,
            [sla.Outage.kept(row) for row in rows],
            goals,
            month=month,
            zone=zone,
            now=now,
            every=every,
        )
        out["outages"] = [
            outage_view(r, zone, role)
            for r in rows
            if r["ended_at"] is None or r["ended_at"] >= span.start
        ]
        out["gaps"] = [
            {
                "began": outage.written(gap["started_at"], zone),
                "ended": outage.written(gap["ended_at"], zone),
            }
            for gap in gaps
        ]  # when, and not how many: those were every customer's
        return out

    @route.get("/api/noc/customers/{customer_id}/sla", operation_id="noc_get_sla")
    async def get_sla(
        customer_id: int,
        request: Request,
        month: str = "",
        every: bool = False,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """One month of the customer's circuits (``month`` as in ``2027-01``; the one under way when
        empty): each circuit that was down (``every`` one, if asked), all of them together, each
        goal of the contract met or not, the outages it was all worked out from, and when this
        appliance dropped traps. Only the settings while it is off."""
        await keeper(request, principal, customer_id)
        return await answer(customer_id, month, principal.role, every=every)

    @route.post("/api/noc/customers/{customer_id}/sla", operation_id="noc_set_sla")
    async def set_sla(
        customer_id: int,
        body: SlaIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Turn the customer's service level on or off, and say what its contract asks: up to ten
        goals, the zone its months begin in, and whether an outage begins at the first alarm or
        when the case was opened. Turning it off keeps what was recorded."""
        await keeper(request, principal, customer_id)
        try:
            sla.zone_of(body.zone)
            goals = sla.goals_of(goal.model_dump() for goal in body.goals)
        except SlaError as exc:
            raise _bad(exc) from exc
        said = {
            "enabled": body.enabled,
            "goals": json.dumps([vars(goal) for goal in goals], ensure_ascii=False),
            "zone": body.zone,
            "begins": body.begins,
        }
        async with ctx.write_txn():
            _fresh(body.version, await store.noc_sla(customer_id))
            await store.noc_put_sla(customer_id, said, time.time(), principal.actor)
            await audited(
                request,
                principal,
                "noc.sla.update",
                customer_id,
                enabled=body.enabled,
                goals=len(goals),
                zone=body.zone,
                begins=body.begins,
            )
        return await answer(customer_id, "", principal.role)

    @route.post("/api/noc/customers/{customer_id}/outages", operation_id="noc_add_outage")
    async def add_outage(
        customer_id: int,
        body: OutageIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Record that one of the customer's circuits was down: on a case (``situation_id``), whose
        times it takes unless others are given, or by hand, for what no alarm ever said."""
        await keeper(request, principal, customer_id)
        now = time.time()
        async with ctx.write_txn():
            row = await kept(customer_id)
            zone, clock = sla.zone_of(str(row["zone"])), None
            if body.situation_id is not None:
                scope = await ctx.scope_for(principal)
                clock = await store.noc_case_clock(body.situation_id, customer_id)
                seen = await ctx.perimeter.situation_in_scope(body.situation_id, scope)
                if clock is None or not clock["theirs"] or not seen:
                    raise HTTPException(status_code=404, detail="this customer has no such case")
            try:
                said = outage.settled(
                    body.model_dump(), zone=zone, now=now, clock=clock, begins=str(row["begins"])
                )
            except SlaError as exc:
                raise _bad(exc) from exc
            circuit = await store.noc_circuit(body.circuit_id)
            if circuit is None or circuit["organization_id"] != customer_id:
                raise HTTPException(status_code=404, detail="no such circuit")
            new = await store.noc_add_outage(
                customer_id, body.circuit_id, body.situation_id, said, now, principal.actor
            )
            if new is None:
                raise HTTPException(status_code=409, detail="the circuit is on this case already")
            await audited(
                request,
                principal,
                "noc.outage.create",
                customer_id,
                outage=new,
                circuit=body.circuit_id,
                situation=body.situation_id,
            )
            made = await store.noc_outage(customer_id, new)
        assert made is not None
        return outage_view(made, zone, principal.role)

    @route.post(
        "/api/noc/customers/{customer_id}/outages/{outage_id}", operation_id="noc_change_outage"
    )
    async def change_outage(
        customer_id: int,
        outage_id: int,
        body: OutageChangeIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Correct one outage, whole: its times, how much of it does not count and why, a note."""
        await keeper(request, principal, customer_id)
        now = time.time()
        async with ctx.write_txn():
            row, current = await kept(customer_id), await store.noc_outage(customer_id, outage_id)
            if current is None:
                raise HTTPException(status_code=404, detail=NO_OUTAGE)
            _fresh(body.version, current)
            zone, sid = sla.zone_of(str(row["zone"])), current["situation_id"]
            clock = None if sid is None else await store.noc_case_clock(int(sid), customer_id)
            try:
                said = outage.settled(
                    body.model_dump(),
                    zone=zone,
                    now=now,
                    clock=clock,
                    begins=str(row["begins"]),
                    current=current,
                )
            except SlaError as exc:
                raise _bad(exc) from exc
            await store.noc_change_outage(outage_id, said, now, principal.actor)
            await audited(
                request,
                principal,
                "noc.outage.update",
                customer_id,
                outage=outage_id,
                circuit=current["circuit_id"],
                counts=said["counts"],
                less_s=said["less_s"],
                reason=said["reason"],
                began_at=[current["began_at"], said["began_at"]],
                ended_at=[current["ended_at"], said["ended_at"]],
            )
            made = await store.noc_outage(customer_id, outage_id)
        assert made is not None
        return outage_view(made, zone, principal.role)

    @route.post(
        "/api/noc/customers/{customer_id}/outages/{outage_id}/delete",
        operation_id="noc_delete_outage",
    )
    async def delete_outage(
        customer_id: int,
        outage_id: int,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Remove an outage recorded by mistake. One that happened and does not count is changed,
        not removed: the report says why."""
        await keeper(request, principal, customer_id)
        async with ctx.write_txn():
            current = await store.noc_outage(customer_id, outage_id)
            if current is None:
                raise HTTPException(status_code=404, detail=NO_OUTAGE)
            await store.noc_delete_outage(outage_id)
            await audited(
                request,
                principal,
                "noc.outage.delete",
                customer_id,
                outage=outage_id,
                circuit=current["circuit_id"],
                situation=current["situation_id"],
                began_at=current["began_at"],
                ended_at=current["ended_at"],
            )
        return {"deleted": True, "id": outage_id}

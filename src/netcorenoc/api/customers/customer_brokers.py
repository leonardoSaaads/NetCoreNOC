"""NOC → a customer → Access: reading through the customer's brokers (ADR #613).

The vault holds what the NOC works on the equipment with. To read — a counter, a port, an optical
power — a customer's broker already has an access of its own, and the NOC may use it without ever
having it: the broker reads, and hands over what the device said. Two people agree to that: the
broker's admin offers it (`brokers/broker_access.py`) and **a custodian of this customer takes it
here**, with a step-up. Turning it off is either's, alone and at once.

A broker is one customer's. Every route names the customer, and a broker of another one is the 404
of one that does not exist.
"""

from __future__ import annotations

import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.core import stepup_gate
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.customers.customer_view import visible_customer
from netcorenoc.api.models.brokeraccess import SideIn
from netcorenoc.api.noc.noc_gate import is_custodian, require_custodian
from netcorenoc.crosscutting.identity import auth


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register a customer's broker routes on `app`."""
    store, security, write_txn = ctx.store, ctx.security, ctx.write_txn
    route = DeclaredRoutes(app)

    async def _brokers(customer_id: int) -> list[dict[str, Any]]:
        return [
            {
                "id": b["id"],
                "name": b["name"],
                "enabled": b["enabled"],
                "remote": b["intake"] == "proxy",
                "kinds": b["kinds"],
                "elements": b["elements"],
                "readable": b["readable"],
                "offered": b["offered_at"] is not None,
                "taken": b["taken_at"] is not None,
                "taken_by": b["taken_by"] or "",
                "on": b["on"],
            }
            for b in await store.customer_brokers(customer_id)
        ]

    @route.get("/api/noc/customers/{customer_id}/brokers", operation_id="noc_customer_brokers")
    async def customer_brokers(
        customer_id: int, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """The customer's brokers, and whether the NOC reads devices through each: ``offered`` by
        the broker's admin, ``taken`` by a custodian here, ``on`` when both. ``readable`` of its
        ``elements`` have an access there. Never what the access is."""
        await visible_customer(ctx, principal, customer_id)
        may = await is_custodian(ctx, request, principal)
        async with store.reading():
            return {"brokers": await _brokers(customer_id), "may_change": may}

    @route.post(
        "/api/noc/customers/{customer_id}/brokers/{broker_id}",
        operation_id="noc_use_customer_broker",
    )
    async def use_customer_broker(
        customer_id: int,
        broker_id: int,
        body: SideIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Read this customer's devices through this broker of theirs, or stop. A custodian's act;
        turning it on takes a step-up."""
        await visible_customer(ctx, principal, customer_id)
        await require_custodian(ctx, request, principal)
        async with store.reading():
            broker = next((b for b in await _brokers(customer_id) if b["id"] == broker_id), None)
        if broker is None:
            raise HTTPException(status_code=404, detail="no such broker")
        proof: dict[str, Any] = {}
        if body.on:
            if not broker["offered"]:
                raise HTTPException(
                    status_code=409, detail="the broker's admin has not allowed it yet"
                )
            outcome = await stepup_gate.confirm(
                ctx,
                request,
                principal,
                body.stepup,
                action="noc.broker.use",
                object_type="broker",
                object_id=str(broker_id),
            )
            proof = outcome.audit()
        async with write_txn():
            await store.share_broker(broker_id, "taken", body.on, time.time(), principal.actor)
            await ctx.perimeter.audit_row(
                request,
                principal,
                "noc.broker.use",
                "ok",
                object_type="broker",
                object_id=str(broker_id),
                details={"customer": customer_id, "on": body.on, **proof},
            )
            out = {"brokers": await _brokers(customer_id), "may_change": True}
        ctx.ports.stale()
        return out

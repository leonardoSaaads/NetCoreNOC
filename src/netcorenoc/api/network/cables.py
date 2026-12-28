"""The cable a person writes (ADR #608): what LLDP cannot see, or a device that does not speak it.

Between two elements of one customer, and only them: a cable to another customer's element answers
as an element that does not exist would. `config.write`, admin-only — impact is read from the
cables, so a wrong one tells a customer their circuit is down. Both writes are audited.
"""

from __future__ import annotations

import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.models.brokers import CableIn
from netcorenoc.crosscutting.identity import auth


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the hand-made cables' routes on `app`."""
    store, security = ctx.store, ctx.security
    audit_row, write_txn = ctx.perimeter.audit_row, ctx.write_txn
    route = DeclaredRoutes(app)

    @route.post("/api/elements/{ne_id}/cables")
    async def add_cable(
        ne_id: int,
        body: CableIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Say that a port of this element goes to another element of the same customer."""
        if body.far_id == ne_id:
            raise HTTPException(status_code=422, detail="a cable joins two elements")
        async with write_txn():
            cable = await store.cable_by_hand(
                ne_id, body.port, body.far_id, body.far_port, time.time()
            )
            if cable is None:
                raise HTTPException(status_code=404, detail="no such NE of this customer")
            await audit_row(
                request,
                principal,
                "ingest.cable.create",
                "ok",
                object_type="ne",
                object_id=str(ne_id),
                details={"cable": cable, **body.model_dump()},
            )
        return {"id": cable}

    @route.delete("/api/elements/{ne_id}/cables/{cable_id}")
    async def remove_cable(
        ne_id: int,
        cable_id: int,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Take out a cable written by hand; one that was read is dropped when it stops being so."""
        async with write_txn():
            if not await store.cable_removed(cable_id, ne_id):
                raise HTTPException(status_code=404, detail="no such cable")
            await audit_row(
                request,
                principal,
                "ingest.cable.delete",
                "ok",
                object_type="ne",
                object_id=str(ne_id),
                details={"cable": cable_id},
            )
        return {"removed": cable_id}

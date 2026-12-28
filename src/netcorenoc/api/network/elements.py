"""`GET /api/elements/{ne_id}` — one element, as the graph's selection panel needs it (v0.22.0).

Clicking a host on the network graph did nothing (item 11). The panel it now opens needs four
facts about one element that no single read served: its name and address, the organization it
belongs to, **its active alarms by severity**, and whether planned work is in force on it. Its
situations and recent traps come from the routes that already answer them, narrowed by `ne_id` in
SQL (`/api/situations?ne_id=`, `/api/activity/groups?ne_id=`).

**No existence oracle.** An element outside the caller's scope takes the same branch, status and
body as one that does not exist (DECISIONS #60). The census is the census the Overview reads,
scoped to this one element, so a band here means what it means there.
"""

from __future__ import annotations

import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException

from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.crosscutting import shaping
from netcorenoc.crosscutting.identity import auth


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the element route on `app`."""
    store, security, scope_for = ctx.store, ctx.security, ctx.scope_for
    broker_scope = ctx.broker_scope
    route = DeclaredRoutes(app)

    @route.get("/api/elements/{ne_id}")
    async def element(ne_id: int, principal: auth.Principal = Depends(security)) -> dict[str, Any]:
        """One element: identity, organization, active alarms by severity, planned work."""
        scope = await scope_for(principal)
        if not scope.allows_ne(ne_id):
            raise HTTPException(status_code=404, detail="no such NE")
        only = frozenset({ne_id})
        async with store.reading():
            ne = await store.get_ne(ne_id)
            if ne is None:
                raise HTTPException(status_code=404, detail="no such NE")
            census = await store.severity_census(only)
            markers = await store.window_markers(time.time(), only)
            org_id = (await store.ne_organizations([ne_id])).get(ne_id)
            reach = (await store.reach_of(int(ne["broker_id"])))[ne_id]
            cables = [c for c in await store.cables_of(ne_id) if scope.allows_ne(int(c["ne_id"]))]
            organization = next(
                (o["name"] for o in await store.list_organizations() if o["id"] == org_id), None
            )
        body = {
            "ne_id": ne_id,
            "ip": ne["ip"],
            "label": ne.get("label"),
            "device": ne.get("label") or ne["ip"],
            "first_seen": ne["first_seen"],
            "last_seen": ne["last_seen"],
            "organization": organization,
            "broker_id": ne["broker_id"],  # ADR #494: which network it is in
            "active_alarms": census["active"],
            "severity": census,
            "maintenance": markers.get(ne_id),
            "reach": reach,  # ADR #605: whether it answers when it is asked
            "cables": [  # ADR #608: to elements the reader sees; another is not even counted
                {**c, "device": c["label"] or c["ip"]} for c in cables
            ],
        }
        return shaping.shape(body, principal.role)  # coarsen the address and the name below editor

    @route.get("/api/inventory")
    async def inventory(
        broker_id: int | None = None, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Every in-scope element with its state, and the totals (v0.23.0, #395).

        The Entities screen's one read: organization, vendor, active alarms by band, components
        learned beneath each element, live situations, last trap, planned work — in a fixed number
        of grouped queries rather than one per element. Scoped in the WHERE clause; `broker_id`
        narrows it to one broker's network (ADR #496).
        """
        scope = await broker_scope(principal, broker_id)
        async with store.reading():
            body = await store.inventory(None if scope.unrestricted else scope.ne_ids)
        return shaping.shape(body, principal.role)  # coarsen addresses and names below editor

    @route.get("/api/elements/{ne_id}/components")
    async def components(
        ne_id: int, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """The components the appliance learned beneath one element, busiest first (#395)."""
        scope = await scope_for(principal)
        if not scope.allows_ne(ne_id):
            raise HTTPException(status_code=404, detail="no such NE")
        async with store.reading():
            if await store.get_ne(ne_id) is None:
                raise HTTPException(status_code=404, detail="no such NE")
            body = await store.components(ne_id)
        return shaping.shape(body, principal.role)

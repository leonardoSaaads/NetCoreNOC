"""NOC → Customers → Circuits: how each one is now (ADR #614).

"Is my circuit up?" is what a customer calls to ask. The answer is read, not remembered: the ports
its path names, through the customer's broker where both sides agreed to it, and the alarms active
now. It is told of the customers the reader may see, and an element outside the reader's scope is
never named, nor its ports shown.
"""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Mapping
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query

from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.customers.circuit_views import NO_CIRCUIT, customer_views, state_of
from netcorenoc.api.customers.customer_view import released, visible_customer
from netcorenoc.api.noc.noc_gate import is_agent
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.noc import circuitlive, circuitstate
from netcorenoc.engine.noc.circuitstate import View

_PORT = ("id", "port", "name", "alias", "state", "since", "read_at", "said", "speed_bps")
_READINGS = ("in_bps", "out_bps", "errors_s", "rx_dbm", "tx_dbm")


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the circuits' live state on `app`."""
    store, security, scope_for = ctx.store, ctx.security, ctx.scope_for
    route = DeclaredRoutes(app)

    async def one(
        principal: auth.Principal, customer_id: int, circuit_id: int
    ) -> tuple[Mapping[str, Any], View]:
        await visible_customer(ctx, principal, customer_id)
        async with store.reading():
            circuit = await store.noc_circuit(circuit_id)
        if circuit is None or circuit["organization_id"] != customer_id:
            raise HTTPException(status_code=404, detail=NO_CIRCUIT)
        if released(circuit, await is_agent(ctx, principal)) is None:
            raise HTTPException(status_code=404, detail=NO_CIRCUIT)
        return circuit, (await customer_views(ctx, principal, customer_id))[circuit_id]

    @route.get("/api/noc/circuits/state", operation_id="noc_circuit_states")
    async def circuit_states(principal: auth.Principal = Depends(security)) -> dict[str, Any]:
        """How many circuits of each customer you may see are ``affected``, ``at_risk``, ``up``,
        ``quiet`` (no alarm reaches them, and nobody reads their ports) or ``unknown`` (their path
        names no device here)."""
        scope = await scope_for(principal)
        circuits, seen = await circuitlive.views(
            store,
            None if scope.unrestricted else scope.orgs,
            scope.allows_ne,
            released_only=await is_agent(ctx, principal),
        )
        whose: dict[int, list[View]] = defaultdict(list)
        for circuit in circuits:
            whose[int(circuit["customer_id"])].append(seen[int(circuit["id"])])
        return {"customers": {str(c): circuitstate.counted(of) for c, of in sorted(whose.items())}}

    @route.get(
        "/api/noc/customers/{customer_id}/circuits/{circuit_id}/live",
        operation_id="noc_circuit_live",
    )
    async def circuit_live(
        customer_id: int, circuit_id: int, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """How one circuit is now: its ``state`` and ``why``, and hop by hop the device it passes
        and its ports as the broker last read them — up, down or switched off, traffic, errors a
        second, light received and sent. A port that is not read says why in ``said``."""
        circuit, view = await one(principal, customer_id, circuit_id)
        scope = await scope_for(principal)
        async with store.reading():
            elements = await store.elements_owned(None if scope.unrestricted else scope.orgs)
        called = {int(e["id"]): str(e["label"] or e["sys_name"] or e["ip"]) for e in elements}
        return {
            **state_of(view),
            "hops": [
                {
                    "site": hop["site"],
                    "segment": hop["segment"],
                    "ne_id": ne_id,
                    "element": called.get(ne_id or 0),
                    "ports": [{k: p[k] for k in (*_PORT, *_READINGS)} for p in ports],
                }
                for hop, (ne_id, ports) in zip(circuit["path"], view.hops, strict=True)
            ],
        }

    @route.get(
        "/api/noc/customers/{customer_id}/circuits/{circuit_id}/ports/{port_id}",
        operation_id="noc_circuit_port",
    )
    async def circuit_port(
        customer_id: int,
        circuit_id: int,
        port_id: int,
        hours: int = Query(default=24, ge=1, le=168),
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """What passed one port of a circuit in the last ``hours`` (up to a week), every five
        minutes: ``at``, and a list for each reading, empty where nothing was read."""
        _circuit, view = await one(principal, customer_id, circuit_id)
        if port_id not in {int(p["id"]) for _ne, ports in view.hops for p in ports}:
            raise HTTPException(status_code=404, detail="no such port on that circuit")
        async with store.reading():
            rows = await store.port_samples(port_id, time.time() - hours * 3600.0)
        columns = [list(c) for c in zip(*rows, strict=True)] or [[] for _ in range(6)]
        return dict(zip(("at", *_READINGS), columns, strict=True))

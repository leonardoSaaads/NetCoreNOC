"""How a customer's circuits are now, for one reader: shared by their list and their own pages
(ADR #614). What an element outside the reader's scope does is never told."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fastapi import HTTPException

from netcorenoc.api.core.context import AppContext
from netcorenoc.api.noc.noc_gate import is_agent
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.noc import circuitlive, circuitstate
from netcorenoc.engine.noc.circuitstate import View

__all__ = ["NO_CIRCUIT", "customer_views", "in_state", "state_of"]

NO_CIRCUIT = "no such circuit"


async def customer_views(
    ctx: AppContext, principal: auth.Principal, customer_id: int
) -> dict[int, View]:
    """Every circuit of one customer, as it is now, for this reader."""
    scope = await ctx.scope_for(principal)
    _circuits, seen = await circuitlive.views(
        ctx.store,
        None if scope.unrestricted else scope.orgs,
        scope.allows_ne,
        of=[customer_id],
        released_only=await is_agent(ctx, principal),
    )
    return seen


def state_of(view: View | None) -> dict[str, Any]:
    """What a list says of a circuit: its state, why, and since when."""
    now = view.now if view else circuitstate.Now(circuitstate.UNKNOWN)
    return {"state": now.state, "why": now.why, "since": now.since or None}


def in_state(views: Mapping[int, View], state: str) -> list[int] | None:
    """The circuits in ``state``, or None when a list asks for every one."""
    if not state:
        return None
    if state not in circuitstate.STATES:
        known = ", ".join(circuitstate.STATES)
        raise HTTPException(status_code=400, detail=f"state: one of {known}")
    return [i for i, view in views.items() if view.now.state == state]

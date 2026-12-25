"""Releasing a customer's information to its AI agents, one item at a time (ADR #515).

Telecom regulation and demanding customers ask the same of an AI agent: it sees only what it must.
So a customer's **contacts, documents and circuits** are each closed to agents until a person
working cases opens that one item — the way a credential is closed to leases until a custodian
switches agents on (ADR #457). Closed, the item does not exist for an agent: its lists leave it out
and reading it is the same 404 as an item that is not there.

* **A person releases, never an agent.** A service token — an agent among them — is refused: no
  program widens what programs may read.
* **Scoped like the rest of the book**: a customer outside the caller's scope is a 404.
* Every change is a `noc.customer.release` audit row naming the item and whether it was opened or
  closed.
"""

from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.customers.customer_view import editor_of, visible_customer
from netcorenoc.api.models.customers import ReleaseIn
from netcorenoc.crosscutting.identity import auth

ONLY_PEOPLE = "only a person releases a customer's information to its agents — never a program"


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the release route on `app`."""
    store, security = ctx.store, ctx.security
    audit_row, write_txn = ctx.perimeter.audit_row, ctx.write_txn
    route = DeclaredRoutes(app)

    @route.post("/api/noc/customers/{customer_id}/release")
    async def release(
        customer_id: int,
        body: ReleaseIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Open (``visible``) or close one contact, document or circuit of the customer to its
        agents."""
        await visible_customer(ctx, principal, customer_id)
        editor = await editor_of(ctx, request, principal)
        editor.require_work()
        if principal.is_token:
            raise HTTPException(status_code=403, detail=ONLY_PEOPLE)
        await ctx.scope_for(principal)  # F34: the customer was checked against it above
        async with write_txn():
            found = await store.noc_release_to_agents(
                body.kind, body.item_id, customer_id, body.visible
            )
            if not found:
                raise HTTPException(status_code=404, detail=f"no such {body.kind}")
            await audit_row(
                request,
                principal,
                "noc.customer.release",
                "ok",
                object_type="organization",
                object_id=str(customer_id),
                details={"kind": body.kind, "item": body.item_id, "visible": body.visible},
            )
        return {"kind": body.kind, "id": body.item_id, "agent_visible": body.visible}

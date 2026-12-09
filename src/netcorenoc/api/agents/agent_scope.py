"""Which customers an AI agent serves (ADR #515).

Some customers, and some laws, ask that an AI agent never see another provider. An agent hired for
some customers therefore holds them twice, written in one transaction:

* in its row (`noc_agent.customers`), which **routing** reads — a case goes only to an agent that
  serves its customer, on the way in, up the chain and by hand (`engine/noc/routing.serves`);
* as its token's entry in the **visibility policy** — `org:<id>` per customer, the selector that
  reaches a customer on both planes (ADR #499) — which every route it calls already enforces: its
  cases, its customers' books, credentials, situations and elements, nothing of anyone else's.

``None`` is every customer, and removes the entry, so the token inherits again.
"""

from __future__ import annotations

from fastapi import HTTPException

from netcorenoc.api.access import scope_subject
from netcorenoc.store import Store

__all__ = ["apply"]


async def apply(
    store: Store,
    agent_id: int,
    token_id: int | None,
    customers: list[int] | None,
    actor: str,
    *,
    retired_token: int | None = None,
) -> list[int] | None:
    """Set the agent's customers, and its token's visibility to match. The caller holds the write
    transaction. ``retired_token``: a token the agent no longer acts with, whose entry goes."""
    wanted = None if customers is None else sorted(set(customers))
    if wanted is not None:
        known = {int(c["id"]) for c in await store.noc_customers()}
        unknown = [c for c in wanted if c not in known]
        if unknown or not wanted:
            raise HTTPException(
                status_code=400,
                detail=f"customers: choose customers the NOC serves (not {unknown or 'none'})",
            )
    await store.noc_set_agent_customers(agent_id, wanted)
    note = f"ADR #515: agent {agent_id} serves {wanted or 'every customer'}"
    if retired_token is not None:
        await scope_subject.set_organizations(store, f"token:{retired_token}", None, actor, note)
    if token_id is not None:
        await scope_subject.set_organizations(store, f"token:{token_id}", wanted, actor, note)
    return wanted

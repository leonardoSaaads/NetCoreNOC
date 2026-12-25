"""One broker's screens: a read narrowed to that network's elements (ADR #496).

A broker's map, Timeline, Entities and figures show its own network alone. That is a **view, not a
permission**: the perimeter decides what a principal may see (`Perimeter.scope_for`, the one
decision site, and the ``broker:<id>`` selector is how a policy limits a person to brokers), and
this narrows that answer to one broker's elements through `shaping.within` — so it can only hide.
The read paths then apply it through the predicate they already apply to a person's visibility,
which is why no read path needed a second filter of its own.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from fastapi import HTTPException

from netcorenoc.crosscutting import shaping
from netcorenoc.crosscutting.identity import auth

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["BrokerScope", "broker_scope", "require_broker", "visible_brokers"]

#: ``await broker_scope(principal, broker_id)`` — the principal's scope, or one broker's part of it.
BrokerScope = Callable[[auth.Principal, int | None], Awaitable[shaping.Scope]]


async def visible_brokers(store: Store, scope: shaping.Scope) -> dict[int, int] | None:
    """**The** answer to "which brokers does this person see?": per broker, how many of its
    elements they see — None when they see every broker (unrestricted).

    A broker is visible when one of its elements is in the scope, when the policy names it
    (``broker:<id>``, ADR #508), or when it belongs to a customer the policy names (``org:<id>``,
    ADR #499) — the last two before its first trap. The caller reads: it is run on a reader.
    Every route that answers about one broker, or lists brokers, asks this one function, so a
    second notion of "a broker you may see" cannot drift from the first.
    """
    if scope.unrestricted:
        return None
    async with store.reading():
        owners = await store.ne_brokers(sorted(scope.ne_ids))
        named = [
            int(r["id"])
            for r in await store.brokers()
            if int(r["organization_id"]) in scope.named_orgs or int(r["id"]) in scope.named_brokers
        ]
    seen: dict[int, int] = dict.fromkeys(named, 0)
    for broker_id in owners.values():
        seen[int(broker_id)] = seen.get(int(broker_id), 0) + 1
    return seen


async def require_broker(store: Store, scope: shaping.Scope, broker_id: int) -> None:
    """A 404 — the one a broker that does not exist answers — for a broker this scope does not
    see, so a per-broker read (its models, its judge, its autonomy) never discloses another
    customer's network, nor that it exists (DECISIONS #60)."""
    visible = await visible_brokers(store, scope)
    if visible is not None and broker_id not in visible:
        raise HTTPException(status_code=404, detail="no such broker")
    async with store.reading():
        if await store.broker(broker_id) is None:
            raise HTTPException(status_code=404, detail="no such broker")


def broker_scope(
    store: Store, scope_for: Callable[[auth.Principal], Awaitable[shaping.Scope]]
) -> BrokerScope:
    """Bind the resolver the read routes call when a screen names a broker."""

    async def resolve(principal: auth.Principal, broker_id: int | None) -> shaping.Scope:
        scope = await scope_for(principal)
        if broker_id is None:
            return scope
        async with store.reading():
            nes = await store.broker_nes(broker_id)
        return shaping.within(scope, nes)

    return resolve

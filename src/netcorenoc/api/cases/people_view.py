"""Who a reader may be shown by name: the people who share a customer with them (ADR #522).

A person limited to some customers works beside the provider's own staff — whoever sees every
customer — and beside the people of their customers. Another customer's staff are not theirs to
know of: their usernames are that customer's, as much as its elements are. So every list of people
a scoped reader is given (the people a ``specified`` post may name, the people an ``@`` offers) is
cut here, by each person's own NOC view — the same resolver the perimeter applies to them.

Read-only and computed per request: one read of the element inventory for the whole list, then the
pure resolver per person. A list of people is tens of rows; an inventory is what the perimeter
already reads on every scoped request.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from typing import TYPE_CHECKING, Any

from netcorenoc.crosscutting import shaping

if TYPE_CHECKING:
    from netcorenoc.api.core.governance_cache import GovernancePolicies
    from netcorenoc.store import Store

__all__ = ["people_seeing"]


async def people_seeing(
    store: Store,
    governance: GovernancePolicies,
    people: Sequence[Mapping[str, Any]],
    *,
    reader: shaping.Scope | None = None,
    customers: Collection[int] | None = None,
) -> list[Mapping[str, Any]]:
    """The rows of ``people`` (``id`` and ``role``) this reader may be shown.

    ``reader`` — a scoped reader is shown the people whose NOC view shares a customer with theirs,
    or sees every customer; an unrestricted reader (or None) every one. ``customers`` — only the
    people who see the records of one of them, as for a case with their elements in it: mentioning
    someone who cannot open the case would tell them of it. The caller holds no write: this reads.
    """
    if (reader is None or reader.unrestricted) and customers is None:
        return list(people)
    async with store.reading():
        await governance.load()
        policy = governance.scope
        nes = await store.list_ne_for_scope() if policy is not None else []
    if policy is None:  # no visibility policy: everyone sees everything
        return list(people)
    out = []  # a malformed policy is the resolver's to fail closed on, as for the perimeter
    for person in people:
        ref = f"user:{int(person['id'])}"
        role = str(person.get("role") or "viewer")
        if shaping.never_scoped(role, ref, bool(person.get("is_owner")), policy):
            out.append(person)
            continue
        theirs = shaping.visible_nes(role, ref, policy, nes).for_noc()
        if customers is not None and not any(theirs.allows_org(c) for c in customers):
            continue
        shares = reader is None or reader.unrestricted or theirs.unrestricted
        if not (shares or theirs.orgs & reader.orgs):  # type: ignore[union-attr]
            continue
        out.append(person)
    return out

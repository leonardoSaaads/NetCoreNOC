"""What a person's groups at the provider give them here: a role, and a reach (ADR #571).

An admin writes rules — *members of `noc-operators` are editors, on these brokers and these
customers* — and the provider says which groups a person is in. **No rule matches, no access**: a
person the provider knows is not, by that alone, a person this appliance serves.

Several rules may match. The **highest role wins, and only the rules that give it say how far it
reaches**: someone who may read everything and edit one broker is an editor of that broker, not an
editor of everything. Adding the wider rule's reach to the higher role would hand out a power no
rule names.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass

from netcorenoc.crosscutting.rbac import ROLE_RANK

__all__ = ["Access", "GroupRule", "access_for"]


@dataclass(frozen=True)
class GroupRule:
    """One group and what it gives. ``None`` on a plane is every broker, or every customer."""

    group: str
    role: str
    brokers: tuple[int, ...] | None = None
    customers: tuple[int, ...] | None = None


@dataclass(frozen=True)
class Access:
    """A role and its reach, as `scope_subject.set_access` takes it: ``None`` is all, [] none."""

    role: str
    brokers: tuple[int, ...] | None
    customers: tuple[int, ...] | None


def _union(planes: Iterable[tuple[int, ...] | None]) -> tuple[int, ...] | None:
    seen: set[int] = set()
    for plane in planes:
        if plane is None:
            return None
        seen.update(plane)
    return tuple(sorted(seen))


def access_for(rules: Iterable[GroupRule], groups: Collection[str]) -> Access | None:
    """The access these groups give, or None: no rule names any of them."""
    matched = [rule for rule in rules if rule.group in groups]
    if not matched:
        return None
    role = max((rule.role for rule in matched), key=lambda name: ROLE_RANK[name])
    giving = [rule for rule in matched if rule.role == role]
    return Access(role, _union(r.brokers for r in giving), _union(r.customers for r in giving))

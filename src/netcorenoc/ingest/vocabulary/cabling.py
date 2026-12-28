"""Which tellings are of one cable (ADR #608).

The devices, a customer's inventory and a person may each tell of the same cable, and each calls
its ports as it likes: `GigabitEthernet0/0/1`, `Gi0/0/1`, `uplink`. Counted apart, a cable that was
cut would seem to leave another one standing. So between two elements a telling joins another
source's when a port is the same one, and when nothing says that it is not; it is a cable of its
own when its port is plainly another, or when its source tells of more of them. Pure.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from itertools import groupby
from typing import Any

__all__ = ["one_each"]

#: Shelf, slot and port at the end of a port's name: `0/0/1` of `GigabitEthernet0/0/1`.
_PLACE = re.compile(r"\d+(?:[/.:-]\d+)+$")
_DIGITS = re.compile(r"\d+")

Telling = Mapping[str, Any]


def _same_port(one: str, other: str) -> bool | None:
    """Whether two names are of one port of one element; None when they do not say."""
    one, other = one.strip().casefold(), other.strip().casefold()
    if not one or not other:
        return None
    if one == other or _DIGITS.sub("#", one) == _DIGITS.sub("#", other):
        return one == other
    places = [_DIGITS.findall(found[0]) for name in (one, other) if (found := _PLACE.search(name))]
    if len(places) == 2 and len(places[0]) == len(places[1]):
        return places[0] == places[1]
    return None


def _same(one: Telling, other: Telling) -> bool | None:
    ends = {_same_port(str(one[end]), str(other[end])) for end in ("a_port", "z_port")}
    return False if False in ends else True if True in ends else None


def _joined(tellings: list[Telling]) -> list[list[Telling]]:
    """The cables between two elements, from the source that tells of the most."""
    said = {
        source: list(of)
        for source, of in groupby(
            sorted(tellings, key=lambda t: str(t["source"])), key=lambda t: str(t["source"])
        )
    }
    cables: list[list[Telling]] = []
    for source in sorted(said, key=lambda s: (-len(said[s]), s)):
        free, waiting = list(cables), said[source]
        for sure in (True, None):  # those whose port is the same first, then those that may be
            left = []
            for telling in waiting:
                for cable in free:
                    answers = {_same(telling, other) for other in cable}
                    if False not in answers and (True in answers or sure is None):
                        cable.append(telling)
                        free.remove(cable)
                        break
                else:
                    left.append(telling)
            waiting = left
        cables += [[telling] for telling in waiting]
    return cables


def one_each(tellings: Iterable[Telling]) -> list[list[Telling]]:
    """The cables, each with all that is said of it. A telling: ``a_ne_id``, ``a_port``,
    ``z_ne_id``, ``z_port`` and ``source``, the lower element first."""
    between: dict[tuple[int, int], list[Telling]] = {}
    for telling in tellings:
        between.setdefault((int(telling["a_ne_id"]), int(telling["z_ne_id"])), []).append(telling)
    return [cable for of in between.values() for cable in _joined(of)]

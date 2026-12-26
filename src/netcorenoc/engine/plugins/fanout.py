"""Which plugins are told what, from what happened on the cases (ADR #580). Pure.

**A plugin is told about its own customer's cases and no other's.** The customer of each case comes
with it from the database, and :func:`plan` gives it to that customer's plugins alone; the statement
that stores what is owed asks the same question again (`store/plugins/outbox.py`), so neither is
the only thing that stands between two customers. A case that touches equipment of a second customer
belongs to nobody here: it comes with none, and is told to none.

What changed on one case since the last look is one piece of news, however many statements made it:
a case opened, queued and raised in the same second is a new case, said once. What somebody wrote
meanwhile keeps its place: what changed before it is told before it. Which of the things that
happened a plugin tells is its document's to say, in the order of
:data:`~netcorenoc.engine.plugins.model.CASE_EVENTS`.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from itertools import groupby
from typing import Any

from netcorenoc.engine.noc.cases import PENDING
from netcorenoc.engine.plugins.model import CASE_EVENTS
from netcorenoc.engine.plugins.values import of_post

__all__ = ["Listener", "Owed", "plan"]

Row = Mapping[str, Any]
#: Somebody had the case: leaving one of these for the queue is news.
_HELD = PENDING | {"working", "validate"}
_RANK = {"minor": 0, "major": 1, "critical": 2}


@dataclass(frozen=True)
class Listener:
    """A plugin that is on, and the case events its document has rules for."""

    plugin_id: int
    ref: str
    customer_id: int
    since: float
    events: frozenset[str]


@dataclass(frozen=True)
class Owed:
    plugin_id: int
    situation_id: int | None
    key: str
    events: tuple[str, ...]
    facts: Mapping[str, Any]


def _happened(changes: Sequence[Row]) -> set[str]:
    """What these changes of one case were."""
    first, last = changes[0], changes[-1]
    found = set()
    if last["status"] == "resolved" and first["was_status"] != "resolved":
        found.add("case.resolved")
    if first["was_status"] is None:
        found.add("case.opened")
    if any(c["to_people"] for c in changes):
        found.add("case.people")
    before = _RANK.get(first["was_priority"] or "", 9)
    if _RANK.get(last["priority"], 0) > before:
        found.add("case.raised")
    went, came = last["status"], first["was_status"]
    if went != came and (went in _HELD or (went == "queue" and came in _HELD)):
        found.add("case.changed")
    return found


def _mine(on: Sequence[Listener], row: Row, at: float) -> Iterator[Listener]:
    """The plugins of the customer whose case it is, switched on by then."""
    for one in on:
        if one.customer_id == row["customer_id"] and at >= one.since:
            yield one


def _of_changes(on: Sequence[Listener], changes: Sequence[Row]) -> Iterator[Owed]:
    first, last = changes[0], changes[-1]
    facts = {
        "was_status": first["was_status"],
        "status": last["status"],
        "was_priority": first["was_priority"],
        "priority": last["priority"],
        "owner": last["owner_name"],
    }
    happened = _happened(changes)
    for one in _mine(on, last, last["at"]):
        events = tuple(e for e in CASE_EVENTS if e in happened and e in one.events)
        if events:
            key = f"change:{last['id']}"
            yield Owed(one.plugin_id, int(last["situation_id"]), key, events, facts)


def _of_post(on: Sequence[Listener], change: Row) -> Iterator[Owed]:
    """What somebody wrote, to every plugin but the one it came through."""
    facts = {"priority": change["priority"], "status": change["status"], **of_post(change)}
    for one in _mine(on, change, change["at"]):
        if "case.message" not in one.events:
            continue
        if str(change["author_ref"] or "").startswith(f"plugin:{one.ref}:"):
            continue
        key = f"post:{change['post_id']}"
        yield Owed(one.plugin_id, int(change["situation_id"]), key, ("case.message",), facts)


def plan(on: Sequence[Listener], changes: Iterable[Row], late: Iterable[Row]) -> list[Owed]:
    """Everything owed: ``changes`` in the order they were made, ``late`` the cases nobody took in
    time, each with the plugins already told."""
    owed: list[Owed] = []
    by_case = sorted(changes, key=lambda c: (c["situation_id"], c["id"]))
    for (_case, wrote), rows in groupby(by_case, key=lambda c: (c["situation_id"], c["post_id"])):
        made = list(rows)
        owed += _of_changes(on, made) if wrote is None else _of_post(on, made[0])
    for cycle in late:
        facts = {"priority": cycle["priority"], "target_s": cycle["target_s"]}
        for one in _mine(on, cycle, cycle["late_at"]):
            if "case.late" in one.events and one.plugin_id not in cycle["told"]:
                key, sid = f"late:{cycle['id']}", int(cycle["situation_id"])
                owed.append(Owed(one.plugin_id, sid, key, ("case.late",), facts))
    return owed

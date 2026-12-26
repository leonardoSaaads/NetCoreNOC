"""Which destination hears what, from what changed on the cases (ADR #579). Pure.

What changed on one case since the outbox last looked is one piece of news, however many statements
made it: a case opened, queued and raised in the same second is a new case, said once. Of the
things that happened, a destination is told the first it asked for, in the order of
:data:`~netcorenoc.engine.integrations.model.EVENTS`. When it asked for none of them, the message
it may already have is still brought up to date, in silence.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from itertools import groupby
from typing import Any

from netcorenoc.engine.integrations.catalogue import KINDS
from netcorenoc.engine.integrations.model import EVENTS, PRIORITY_RANK
from netcorenoc.engine.noc.cases import PENDING

__all__ = ["Delivery", "plan"]

Row = Mapping[str, Any]
#: Somebody had the case: leaving one of these for the queue is news.
_HELD = PENDING | {"working", "validate"}


@dataclass(frozen=True)
class Delivery:
    integration_id: int
    situation_id: int
    key: str
    event: str
    loud: bool
    facts: dict[str, Any]


def _rank(priority: str | None) -> int:
    return PRIORITY_RANK.get(priority or "", -1)


def _serves(integration: Row, customer: int | None) -> bool:
    mine = integration["customers"]
    return mine is None or customer in mine


def _happened(changes: Sequence[Row], lowest: int) -> list[str]:
    """What these changes of one case were, for a destination that hears from ``lowest`` up."""
    first, last = changes[0], changes[-1]
    before, after = _rank(first["was_priority"]), _rank(last["priority"])
    found = set()
    if last["status"] == "resolved" and first["was_status"] != "resolved":
        found.add("resolved")
    # A case that was too small to be told about and no longer is, is new to this destination.
    if first["was_status"] is None or before < lowest <= after:
        found.add("opened")
    if any(c["to_people"] for c in changes):
        found.add("people")
    if first["was_priority"] is not None and after > before:
        found.add("raised")
    went, came = last["status"], first["was_status"]
    if went != came and (went in _HELD or (went == "queue" and came in _HELD)):
        found.add("moved")
    return [event for event in EVENTS if event in found]


def _of_changes(on: Sequence[Row], changes: Sequence[Row]) -> Iterator[Delivery]:
    first, last = changes[0], changes[-1]
    facts = {
        "was_status": first["was_status"],
        "status": last["status"],
        "was_priority": first["was_priority"],
        "priority": last["priority"],
        "owner": last["owner_name"],
    }
    for integration in on:
        lowest = _rank(integration["min_priority"])
        if last["at"] < integration["enabled_at"] or not _serves(integration, last["customer_id"]):
            continue
        happened = _happened(changes, lowest)
        if not happened:
            continue
        chosen = None
        if _rank(last["priority"]) >= lowest:
            chosen = next((e for e in happened if e in integration["events"]), None)
        if chosen is None and not KINDS[integration["kind"]].follows:
            continue
        yield Delivery(
            int(integration["id"]),
            int(last["situation_id"]),
            f"change:{last['id']}",
            chosen or happened[0],
            chosen is not None,
            facts,
        )


def _of_late(on: Sequence[Row], cycle: Row) -> Iterator[Delivery]:
    for integration in on:
        if (
            "late" in integration["events"]
            and integration["id"] not in cycle["told"]
            and cycle["late_at"] >= integration["enabled_at"]
            and _rank(cycle["priority"]) >= _rank(integration["min_priority"])
            and _serves(integration, cycle["customer_id"])
        ):
            facts = {"priority": cycle["priority"], "target_s": cycle["target_s"]}
            key = f"late:{cycle['id']}"
            yield Delivery(
                int(integration["id"]), int(cycle["situation_id"]), key, "late", True, facts
            )


def plan(on: Iterable[Row], changes: Iterable[Row], late: Iterable[Row]) -> list[Delivery]:
    """Every notice owed: ``on`` the destinations switched on, ``changes`` in the order they were
    made, ``late`` the cases nobody took in time, each with the destinations already told."""
    known = [i for i in on if i["kind"] in KINDS]
    owed: list[Delivery] = []
    by_case = sorted(changes, key=lambda c: (c["situation_id"], c["id"]))
    for _case, made in groupby(by_case, key=lambda c: c["situation_id"]):
        owed += _of_changes(known, list(made))
    for cycle in late:
        owed += _of_late(known, cycle)
    return owed

"""A delivery and its case as the notice an adapter sends (ADR #580). Pure.

What happened is told as it was then; what the case is, as it is now, so a notice that waited for
an hour does not describe a case nobody has any more. Where a destination hides names, the title,
the customer and the people never reach the adapter: there is nothing for it to leave out.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from netcorenoc.engine.integrations.model import TEST, Notice
from netcorenoc.engine.noc.cases import PENDING, PRIORITIES, RESOLUTIONS, STATUSES

__all__ = ["OVER", "compose", "duration", "test"]

#: A case in one of these is over: nothing but its end is still worth telling.
OVER = frozenset({"resolved", "closed"})


def duration(seconds: float) -> str:
    """How long, in the two largest units: ``25 min``, ``1 h 05 min``, ``3 d 4 h``."""
    minutes = max(0, round(seconds / 60))
    if not minutes:
        return "under a minute"
    if minutes < 60:
        return f"{minutes} min"
    hours, minutes = divmod(minutes, 60)
    if hours < 48:
        return f"{hours} h {minutes:02d} min" if minutes else f"{hours} h"
    days, hours = divmod(hours, 24)
    return f"{days} d {hours} h" if hours else f"{days} d"


def _raised(facts: Mapping[str, Any]) -> str:
    return f"Priority raised from {facts['was_priority']} to {facts['priority']}"


def _moved(facts: Mapping[str, Any], names: bool) -> str:
    status, owner = str(facts["status"]), facts.get("owner")
    if status == "working":
        return f"Taken by {owner}" if owner and names else "Taken"
    if status in PENDING:
        return STATUSES[status]
    if status == "validate":
        return "It looks over: its owner confirms it"
    return "Back in the NOC queue"


def _line(event: str, facts: Mapping[str, Any], case: Mapping[str, Any], names: bool) -> str:
    if event == "opened":
        if facts["was_status"] is not None:
            return _raised(facts)
        return f"New {PRIORITIES[facts['priority']].lower()} case"
    if event == "late":
        return f"Nobody took it in {duration(facts['target_s'])}"
    if event == "people":
        return "The agents handed it to the NOC team"
    if event == "raised":
        return _raised(facts)
    if event == "resolved":
        how = RESOLUTIONS.get(str(case.get("resolution")), "Resolved")
        end = case.get("resolved_at")
        return how if end is None else f"{how}, in {duration(end - case['opened_at'])}"
    return _moved(facts, names)


def compose(delivery: Mapping[str, Any], case: Mapping[str, Any], names: bool, base: str) -> Notice:
    """``delivery`` as a notice about ``case`` as it is now; ``base`` is the console's address."""
    status, sid = str(case["status"]), int(case["situation_id"])
    title = case.get("title") or case.get("situation_name")
    return Notice(
        key=str(delivery["key"]),
        event=str(delivery["event"]),
        loud=bool(delivery["loud"]),
        at=float(delivery["created_at"]),
        line=_line(str(delivery["event"]), delivery["facts"], case, names),
        case_id=sid,
        priority=str(case["priority"]),
        # A new case is on its way to the queue, where the next look of the case loop puts it.
        status=STATUSES["queue" if status == "new" else status],
        held=case.get("owner_name") is not None and status not in OVER,
        over=status in OVER,
        title=str(title)[:300] if title and names else None,
        customer=case.get("customer_name") if names else None,
        owner=case.get("owner_name") if names else None,
        url=f"{base}/#/cases/{sid}" if base else None,
        thread=delivery.get("thread"),
    )


def test(name: str, at: float) -> Notice:
    """The message a person asks for to see where it lands."""
    line = f"NetCoreNOC can reach this place. Notices from “{name}” arrive here."
    return Notice(
        key=f"test:{int(at * 1000)}",
        event=TEST,
        loud=True,
        at=at,
        line=line,
        case_id=0,
        priority="minor",
        status="",
        held=False,
        over=False,
    )

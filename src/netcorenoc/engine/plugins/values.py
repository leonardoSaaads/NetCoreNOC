"""A case, and what happened on it, as the values a document names (ADR #580).

What happened is told as it was then; what the case is, as it is now, so something that waited for
an hour does not describe a case nobody has any more. A message's text leaves with its IP addresses
coarsened, as the console shows it to whoever may not see people (`engine/noc/feed.py`). Pure.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import Any

from netcorenoc.engine.noc.cases import PENDING, PRIORITIES, RESOLUTIONS, STATUSES
from netcorenoc.engine.noc.feed import author_label, mask_addresses

__all__ = ["OVER", "duration", "line", "of_case", "of_event", "of_post", "of_test", "open_cases"]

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


def _when(at: float) -> str:
    return datetime.fromtimestamp(at, UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _changed(facts: Mapping[str, Any]) -> str:
    status, owner = str(facts["status"]), facts.get("owner")
    if status == "working":
        return f"Taken by {owner}" if owner else "Taken"
    if status in PENDING:
        return STATUSES[status]
    if status == "validate":
        return "It looks over: its owner confirms it"
    return "Back in the NOC queue"


def line(event: str, facts: Mapping[str, Any], case: Mapping[str, Any]) -> str:
    """What happened, in a sentence."""
    if event == "case.opened":
        return f"New {PRIORITIES[str(facts['priority'])].lower()} case"
    if event == "case.late":
        return f"Nobody took it in {duration(float(facts['target_s']))}"
    if event == "case.people":
        return "The agents handed it to the NOC team"
    if event == "case.raised":
        return f"Priority raised from {facts['was_priority']} to {facts['priority']}"
    if event == "case.resolved":
        how = RESOLUTIONS.get(str(case.get("resolution")), "Resolved")
        end = case.get("resolved_at")
        return how if end is None else f"{how}, in {duration(end - case['opened_at'])}"
    if event == "case.message":
        return f"{facts['message.author']} wrote in it"
    if event == "message.unmatched":
        return str(facts.get("why") or "")
    return _changed(facts) if event == "case.changed" else ""


def of_case(case: Mapping[str, Any], row: Mapping[str, Any], base: str) -> dict[str, Any]:
    """The case as it is now, for the plugin of ``row``, whose customer's it is; ``base`` is the
    console's address."""
    sid, status = int(case["situation_id"]), str(case["status"])
    name = case.get("title") or case.get("situation_name") or f"Case {sid}"
    return {
        "case.id": sid,
        "case.title": str(name)[:300],
        "case.priority": str(case["priority"]),
        # A new case is on its way to the queue, where the next look of the case loop puts it.
        "case.status": STATUSES["queue" if status == "new" else status],
        "case.over": status in OVER,
        "case.owner": "" if status in OVER else case.get("owner_name") or "",
        "case.customer": str(row["customer"]),
        "case.url": f"{base}/#/cases/{sid}" if base else "",
        "case.command": f"/case_{sid}",
        "case.key": f"netcorenoc-{row['ref']}-{sid}",
        "case.opened": _when(float(case["opened_at"])),
        "case.description": case.get("description") or "",
        "case.summary": case.get("executive_summary") or "",
        "case.analysis": case.get("current_analysis") or "",
        "case.next_step": case.get("noc_next_step") or "",
        "case.solution": case.get("solution") or "",
    }


def of_event(event: str, key: str, at: float, said: str) -> dict[str, Any]:
    return {
        "event.name": event.partition(".")[2],
        "event.line": said,
        "event.key": key,
        "event.at": _when(at),
    }


def of_test(name: str, at: float) -> dict[str, Any]:
    """The values a try has: no case, and nothing that happened."""
    return {"plugin.name": name, **of_event("test.try", f"try:{int(at * 1000)}", at, "A try")}


def of_post(post: Mapping[str, Any]) -> dict[str, Any]:
    """What somebody wrote in the case, by role and by name."""
    return {
        "message.text": mask_addresses(str(post["body"])),
        "message.author": author_label(str(post["author_kind"]), post["author_role"]),
        "message.name": str(post["author_name"] or ""),
    }


def open_cases(cases: Iterable[Mapping[str, Any]]) -> str:
    """The customer's open cases, a line each with what to type to write in it."""
    lines = [
        f"/case_{c['situation_id']} — {c['title']} ({STATUSES.get(str(c['status']), 'New')})"
        for c in cases
    ]
    return "\n".join(lines[:20]) or "There is no open case."

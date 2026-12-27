"""One circuit, down from then to then: what a person said of it, checked (ADR #587).

**On a case, its times are the case's** until a person writes others: it begins at the first alarm
of its fault, or when the case was opened (the customer's contract says which), and ends when the
case is restored. Without one — the alarm never came, the customer called — a person says both.

**Whatever does not count says why.** An outage left out of a customer's report is the first thing
the customer asks about.

Pure.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from typing import Any
from zoneinfo import ZoneInfo

from netcorenoc.engine.noc.sla import SlaError

__all__ = ["REASONS", "moment", "settled", "written"]

#: Why an outage, or part of it, does not count. The database's own list (0066).
REASONS: dict[str, str] = {
    "maintenance": "Planned maintenance",
    "customer": "Customer's side: power, access, its equipment",
    "force_majeure": "Force majeure",
    "other": "Other",
}


def moment(text: str, zone: ZoneInfo) -> float:
    """What a person wrote as a time, in the customer's zone when it names none."""
    try:
        when = dt.datetime.fromisoformat(text.strip())
        when = when if when.tzinfo else when.replace(tzinfo=zone)
        if not 2000 <= when.year < 2100:
            raise ValueError
        return when.timestamp()
    except (ValueError, OverflowError) as exc:
        raise SlaError(f"{text[:40]!r} is not a time, as in 2027-01-31T09:30") from exc


def written(at: float | None, zone: ZoneInfo) -> str | None:
    """A moment to the minute, on the customer's clock: what a person changes."""
    return None if at is None else f"{dt.datetime.fromtimestamp(at, zone):%Y-%m-%dT%H:%M}"


def settled(
    said: Mapping[str, Any],
    *,
    zone: ZoneInfo,
    now: float,
    clock: Mapping[str, Any] | None = None,
    begins: str = "alarm",
    current: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The outage as it is kept. ``clock`` is its case's, when it is on one; ``current`` is what it
    was, so that a time shown to the minute and sent back unchanged keeps its seconds."""

    def at(name: str) -> float | None:
        text = said.get(name)
        if not text:
            return None
        known = None if current is None else current[f"{name}_at"]
        return float(known) if known and text == written(known, zone) else moment(text, zone)

    began, ended = at("began"), at("ended")
    untouched = current is not None and current["follows"] and ended == current["ended_at"]
    follows = clock is not None and (ended is None or untouched)
    if clock is not None:
        began = float(clock[begins]) if began is None else began
        ended = clock["restored_at"] if follows else ended
    if began is None:
        raise SlaError("began: when did it go down?")
    if began > now or (ended is not None and ended > now):
        raise SlaError("an outage is written once it happened: that time is still to come")
    if ended is not None and ended < began:
        raise SlaError(
            "the case was restored before that" if follows else "it ends before it began"
        )
    counts, less_s = bool(said["counts"]), float(said["less_minutes"]) * 60.0
    reason = str(said["reason"]) if less_s > 0.0 or not counts else ""
    if (less_s > 0.0 or not counts) and reason not in REASONS:
        raise SlaError("reason: say why it does not count")
    return {
        "began_at": began,
        "ended_at": ended,
        "follows": follows,
        "counts": counts,
        "less_s": less_s if counts else 0.0,
        "reason": reason,
        "note": " ".join(str(said["note"]).split()),
    }

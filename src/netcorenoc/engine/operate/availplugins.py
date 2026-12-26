"""The customers' plugins, watched: one that reaches nobody is said before the night it matters.

A pager nobody can reach looks exactly like a quiet night. So a plugin that has been failing for a
few minutes is a warning on the bell and in Settings → Availability, with the other side's own
reason; a shorter failure is what the retries are for.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from netcorenoc.engine.operate.availdb import age, check

__all__ = ["check_plugins"]

KEY, LABEL = "plugins", "Plugins"
#: A failure shorter than this is a retry, not a warning.
TOLD_AFTER_S = 180.0


def check_plugins(rows: Iterable[Mapping[str, Any]], now: float) -> list[dict[str, Any]]:
    """One check for all of them, or none when nothing is switched on."""
    on = list(rows)
    if not on:
        return []
    failing = [r for r in on if r["error_at"] is not None and now - r["error_at"] > TOLD_AFTER_S]
    if not failing:
        return [check(KEY, "ok", LABEL, f"{len(on)} on, each doing what it is asked.")]
    first = failing[0]
    more = f" {len(failing) - 1} more fail too." if len(failing) > 1 else ""
    detail = (
        f"“{first['name']}” of {first['customer']} has failed for {age(now - first['error_at'])}: "
        f"{first['error']}.{more} What it is owed waits and is tried again (the customer's page)."
    )
    return [check(KEY, "warn", LABEL, detail)]

"""Erasing what a customer no longer wants kept of its closed cases (ADR #611).

Nothing goes until somebody sets a rule on a customer's page. From then on the case loop calls
:func:`sweep`, which erases a few cases a transaction, off the ingest path, and writes in the audit
log whose they were and which: a person who looks for a case that is gone finds when and why. What
stays of it — when it opened and closed, how it ended, its circuits' outages — is what the
customer's service level and the NOC's figures are made of.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from netcorenoc.crosscutting.auditing import audit

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["BATCH", "BUDGET_S", "CHOICES", "sweep"]

#: What the console offers, in days; the API takes any number from 30 to 3650.
CHOICES = (90, 180, 365, 730, 1825)
#: Cases a transaction: each holds the store's lock, which the ingest path also takes.
BATCH = 20
#: How long one pass may go on; the next takes it from there.
BUDGET_S = 5.0
_STATEMENT_MS = 20_000


async def sweep(store: Store, *, budget_s: float = BUDGET_S) -> dict[str, int]:
    """Erase what is past its keeping; how many cases lost their files, and how many everything."""
    gone = {"cases": 0, "files": 0}
    began = time.monotonic()
    for what in gone:  # a case that goes whole needs no pass for its files
        while time.monotonic() - began < budget_s:
            async with store.lock:
                try:
                    await store.limit_statements(_STATEMENT_MS)
                    erased = await store.erase_cases(what, BATCH)
                    by_customer: dict[tuple[int, ...], list[int]] = {}
                    for sid, whose in erased:
                        by_customer.setdefault(tuple(whose), []).append(sid)
                    for customers, cases in by_customer.items():
                        await audit.write_event(
                            store,
                            ts=time.time(),
                            actor="system",
                            role=None,
                            source_ip=None,
                            action="noc.records.erase",
                            outcome="ok",
                            details={"what": what, "cases": cases},
                            customers=customers,
                        )
                    await store.commit()
                except BaseException:
                    await store.rollback()
                    raise
            gone[what] += len(erased)
            if len(erased) < BATCH:
                break
    return gone

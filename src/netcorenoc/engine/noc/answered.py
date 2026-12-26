"""What a customer's own words do to their case, however they came in (ADRs #481, #582).

A case that waited goes back to the queue, for whichever agent is free; one an agent is working
wakes that agent. The words themselves are on the feed already: the caller posted them, in the same
transaction, under ``store.lock``.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from netcorenoc.engine.noc import case_ops, cases
from netcorenoc.engine.noc.agents import WORKING

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["customer_wrote"]


async def customer_wrote(store: Store, case: Mapping[str, Any], reason: str, now: float) -> None:
    sid = int(case["situation_id"])
    if case["status"] in cases.PENDING:
        await case_ops.requeue(store, sid, reason, now, rebalance=True)
    elif case["status"] in ("working", "validate") and case.get("agent_id") is not None:
        agent = await store.noc_agent(int(case["agent_id"]))
        if agent is not None and agent["status"] in WORKING and agent["adapter"] != "external":
            await store.noc_wake(int(agent["id"]), "assignment", sid, "system", now)

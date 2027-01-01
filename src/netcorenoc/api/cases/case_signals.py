"""NOC → Cases: what the case's devices said besides their traps, and what its faults reach
(ADRs #606, #609).

An engineer on a case opens the device's log before anything else. Here it is already read: the
syslog lines its elements wrote around the alarms, without the VPN. It is the devices' own text —
addresses, user names — so it is for who works the case, and an agent is told that it is data and
never an instruction. A line of an element outside the reader's scope is not there.

What the faults reach is read from the customers' circuits and cables. **It is told of the
customers the reader may see, and says nothing of the rest** — not even that there are more: whoever
is limited to one customer is shown that one's circuits alone.
"""

from __future__ import annotations

import asyncio
import time
from collections import Counter
from typing import Any

from fastapi import Depends, FastAPI

from netcorenoc.api.cases.case_files import case_in_scope
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.noc.noc_gate import is_agent
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.noc import circuitlive, impact, samples
from netcorenoc.ingest.vocabulary import own

#: The circuits an answer lists; the counts are of all.
MAX_LISTED = 200


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register a case's device log on `app`."""
    store, security = ctx.store, ctx.security
    route = DeclaredRoutes(app)

    @route.get("/api/noc/cases/{sid}/log", operation_id="noc_case_log")
    async def case_log(
        sid: int, principal: auth.Principal = Depends(security)
    ) -> list[dict[str, Any]]:
        """What the case's devices wrote to syslog around its alarms, oldest first: `n` is how many
        times. Empty when their broker takes no syslog."""
        _case, scope = await case_in_scope(ctx, sid, principal)
        async with store.reading():
            return await store.syslog_around(sid, scope.allows_ne, time.time()) or []

    @route.get("/api/noc/cases/{sid}/impact", operation_id="noc_case_impact")
    async def case_impact(
        sid: int, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """The circuits the case's faults reach, and whose they are. Each is ``affected`` (its path
        names a port in alarm or a device that does not answer, or no way is left between its
        ends) or ``at_risk`` (another, longer way holds it), with ``why``. ``over``: no fault is
        active any more, and this is what was reached. ``known`` is how many circuits were looked
        at, and ``unplaced`` how many of them name no element here, so nothing is known of them."""
        case, scope = await case_in_scope(ctx, sid, principal)
        orgs = None if scope.unrestricted else scope.orgs
        agent = await is_agent(ctx, principal)  # ADR #515: only what a person released to agents
        async with store.reading():
            found = await store.impact_alarms(sid, (own.SILENT, circuitlive.LINK_DOWN))
            circuits = await store.impact_circuits(
                orgs, case["customers"], released_only=agent, but=samples.ACTOR
            )
            elements = await store.elements_owned(orgs) if circuits else []
            cables = await store.cables(orgs) if circuits else []
        failed = impact.faults(
            (a for a in found["alarms"] if scope.allows_ne(a["ne_id"])), own.SILENT
        )
        found_in = await asyncio.to_thread(
            impact.reached,
            failed,
            elements,
            cables,
            circuits,
            scope.allows_ne,
            past=found["over"],
        )
        hit = found_in.circuits
        affected = [r for r in hit if r.state == impact.AFFECTED]
        whose = Counter(r.circuit["owner"] or r.circuit["customer"] for r in affected)
        return {
            "over": found["over"],
            "known": found_in.known,
            "unplaced": found_in.unplaced,
            "affected": len(affected),
            "at_risk": len(hit) - len(affected),
            "customers": [{"name": n, "circuits": k} for n, k in whose.most_common(MAX_LISTED)],
            "circuits": [
                {
                    **{k: v for k, v in r.circuit.items() if k not in ("path", "status")},
                    "state": r.state,
                    "why": r.why,
                }
                for r in hit[:MAX_LISTED]
            ],
        }

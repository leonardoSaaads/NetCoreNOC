"""`GET /api/resources` — the host's readings over the window the Overview asked for (v0.22.0).

The range control on the Overview offered fifteen minutes to seven days, and the four host charts
beneath it drew the same in-memory two hours whatever was picked (F154, ADR #380). This route is the
other half of the repair: the window arrives as a query parameter and reaches SQL, so a different
range is a different read rather than the same rows drawn again.

A CPU percentage names no network element and no principal, but the host carries every customer's
traffic at once: since ADR #522 it is an unrestricted reader's alone, as the current reading on
`/api/stats` is.
"""

from __future__ import annotations

import math
import time
from typing import Any

from fastapi import Depends, FastAPI

from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.crosscutting.identity import auth
from netcorenoc.store.upkeep.host_samples import HOST_SAMPLE_RETENTION_S

#: The same ceiling the timeline's bucketed form uses: a chart cannot resolve more, and it bounds
#: the GROUP BY a caller can ask for.
MAX_BUCKETS = 240


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the host-series route on `app`."""
    store, security, scope_for = ctx.store, ctx.security, ctx.scope_for
    route = DeclaredRoutes(app)

    @route.get("/api/resources")
    async def resources(
        range_s: float = 7200.0, buckets: int = 24, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """CPU, memory, storage, database size and queue depth, bucketed over the last `range_s`.

        The appliance's own host, carrying every customer's traffic: a person limited to some
        customers is given the window with no reading in it, marked ``withheld`` (ADR #522).

        `range_s` is clamped to what the table can hold — a window longer than the retention would
        be a request for readings the appliance deleted, and answering it would draw their absence
        as a quiet week. An empty bucket is `null`, never zero.
        """
        withheld = not (await scope_for(principal)).unrestricted
        span = min(max(60.0, float(range_s)), float(HOST_SAMPLE_RETENTION_S))
        wanted = min(max(int(buckets), 2), MAX_BUCKETS)
        # The window ends on a bucket boundary, so two polls inside one bucket read the same
        # buckets: the chart does not shimmer as its edges slide by a few seconds each poll.
        width = span / wanted
        until = math.ceil(time.time() / width) * width
        async with store.reading():
            out = await store.host_series(since=until - span, until=until, buckets=wanted)
        if withheld:
            out = {
                **out,
                "samples": 0,
                "measured_from": None,
                "series": {key: [None] * wanted for key in out["series"]},
            }
        return {**out, "withheld": withheld}

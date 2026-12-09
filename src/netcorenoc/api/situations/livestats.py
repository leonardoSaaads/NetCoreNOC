"""The live statistics payload, assembled **once** for both surfaces that serve it (F115).

`GET /api/stats` and the `/api/events` stream carry the same object, and until v0.16.7 they built
it twice — two blocks, in two modules, that happened to agree. They stopped agreeing the moment
this release added a key: the census went onto `/api/stats`, the console reads its live figures
from the **stream**, and the Overview's new band rendered *"— critical of an unread count"* over an
appliance whose census was correct on the other route. Found in a browser, which is the only place
it was visible: the behaviour record lists `/api/events` as `NOT_DRIVEN` — a stream has no single
response to hash — so nothing in this repository compares the two.

The duplication is the defect, not the missing key, so the repair is one function rather than a
second copy of the addition. What the two surfaces genuinely differ about stays visible at the call
site: `/api/stats` adds the ingest-gap members, and the stream does not carry them.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from netcorenoc.api.core.broker_view import visible_brokers
from netcorenoc.crosscutting.shaping import Scope
from netcorenoc.engine.operate import autonomy_view, pipeline

if TYPE_CHECKING:
    from netcorenoc.main import Engine
    from netcorenoc.store import Store


async def live_stats(
    store: Store,
    engine: Engine,
    scope: Scope,
    all_warnings: Callable[[], list[str]],
    extra_stats: Callable[[], dict[str, Any]] | None,
    *,
    reader: Scope | None = None,
) -> dict[str, Any]:
    """Every counter both surfaces publish, computed over the principal's visible set.

    ``scope`` is what the counters are computed over — the principal's, or one broker's part of it
    (ADR #496); ``reader`` is the principal's own scope (default: ``scope``). **The appliance's own
    health** — the receiver's counters, the host's resources, the trap pipeline's backlog and the
    operator warnings — is every customer's traffic at once, so only a reader who sees every broker
    is given it (ADR #522): a person limited to some customers is told about their networks alone,
    and autonomy's state over the brokers they see.

    **The caller must hold `store.lock`.** Both call sites already did, around a wider block than
    this — `/api/events` also reads the graph and the situation list under the same lock — so
    taking it here would either deadlock or split one consistent read into two.

    Every enumerating counter is scoped, including the severity census (v0.16.7): a rising
    `unplaced` with nothing visible to explain it is the volume oracle F32 named, one key along.
    """
    out: dict[str, Any] = dict(
        await store.stats()
        if scope.unrestricted
        else await store.scoped_stats(scope.ne_ids, scope.ips)
    )
    out["severity"] = await store.severity_census(None if scope.unrestricted else scope.ne_ids)
    out["latency_p95_s"] = round(engine.latency_p95(), 4)
    appliance = (reader or scope).unrestricted
    out["appliance"] = appliance  # the console hides the appliance's own panels when False
    if appliance:
        # ADRs #447, #450, #451: the trap pipeline — the backlog wherever it waits, each trap's
        # decision latency against the KPI, the delay buckets, the spool. No element named.
        out["classification"] = pipeline.live_report(engine, time.time())
        # What is waiting to be classified: on disk as well as on the queue (#450).
        out["queue_depth"] = out["classification"]["backlog"]
    out["warnings"] = all_warnings() if appliance else []
    # v0.26.0 (ADR #412): the top bar of every screen shows whether autonomy is acting and offers
    # the kill switch, so its state travels with the counters rather than as a second poll.
    # ADR #514: autonomy is each broker's own; the bar says whether it acts in any of them —
    # ADR #522: in any the reader sees, and only theirs are named in a warning.
    visible = await visible_brokers(store, reader or scope)
    state = await autonomy_view.overall(store, visible)
    out["autonomy"] = {k: state[k] for k in ("active", "grades", "suspended")}
    # ADR #525: the mark opens a broker's Autonomy — where it acts, else where it stopped itself.
    pick = "active" if state["active"] else "suspended"
    out["autonomy"]["broker"] = next((b["id"] for b in state["brokers"] if b[pick]), None)
    stopped = [f"Autonomy stopped itself in {b['name']}: {b['reason']}" for b in state["brokers"]
               if b["suspended"]]  # fmt: skip
    out["warnings"] = [*out["warnings"], *stopped]
    if extra_stats is not None and appliance:
        out.update(extra_stats())
    return out

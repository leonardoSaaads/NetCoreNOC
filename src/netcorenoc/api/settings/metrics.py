"""`GET /api/metrics`: the appliance's own numbers, for a Prometheus outside it (ADR #540).

Phase 1 of `docs/plans/high-availability.md` asks for an outside view: a monitor that is not this
appliance, alerting on what this appliance can no longer say once it is down. `/readyz` answers
*is it up*; this answers *is it keeping up, and could it be recovered* — the trap pipeline, the
spool, the database's failover, the last good backup and drill, and each availability check's
state — in the Prometheus text exposition format (0.0.4), which every Prometheus, the OpenTelemetry
Collector's Prometheus receiver and VictoriaMetrics scrape.

**Who may scrape it.** ``stats.read`` — a viewer API token is enough, and the least it should be
— and an **unrestricted** one: the numbers are the appliance's, over every broker, so a principal
scoped to some elements is answered with the version alone and ``netcorenoc_scoped 1``, never
totals that are not theirs (F32; the appliance's warnings are withheld the same way, ADR #522).
Brokers are labelled by id, never by name: a customer's name is not a monitoring label.
"""

from __future__ import annotations

import math
import time

from fastapi import Depends, FastAPI, Request, Response

from netcorenoc import __version__
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.operate.intake import SpoolFeed
from netcorenoc.engine.operate.pipeline import oldest_wait

__all__ = ["CONTENT_TYPE", "Exposition", "collect", "register"]

#: The Prometheus text format's own version (its exposition spec), not this project's.
TEXT_FORMAT = "0.0.4"
CONTENT_TYPE = f"text/plain; version={TEXT_FORMAT}; charset=utf-8"


def _label(value: object) -> str:
    text = str(value).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')
    return f'"{text}"'


def _number(value: object) -> str:
    number = float(value)  # type: ignore[arg-type]
    if math.isnan(number):
        return "NaN"
    if math.isinf(number):
        return "+Inf" if number > 0 else "-Inf"
    return repr(int(number)) if number.is_integer() and abs(number) < 2**53 else repr(number)


class Exposition:
    """Families of samples, each with its HELP and TYPE once, in the order first added."""

    def __init__(self) -> None:
        self.families: dict[str, tuple[str, str, list[str]]] = {}

    def add(
        self, name: str, metric_type: str, help_text: str, value: object, **labels: object
    ) -> None:
        if value is None:
            return
        family = self.families.setdefault(name, (metric_type, help_text, []))
        pairs = ",".join(f"{k}={_label(v)}" for k, v in labels.items())
        family[2].append(
            f"{name}{{{pairs}}} {_number(value)}" if pairs else f"{name} {_number(value)}"
        )

    def text(self) -> str:
        lines: list[str] = []
        for name, (metric_type, help_text, samples) in self.families.items():
            lines += [f"# HELP {name} {help_text}", f"# TYPE {name} {metric_type}", *samples]
        return "\n".join(lines) + "\n"


def collect(ctx: AppContext, now: float) -> str:
    """Every sample, from what the process already holds: no query on the scrape's path."""
    engine, watch, out = ctx.engine, ctx.availability, Exposition()
    out.add("netcorenoc_info", "gauge", "This appliance's version.", 1, version=__version__)
    feed = engine.feed if isinstance(engine.feed, SpoolFeed) else None
    report = engine.deadlines.report(oldest_wait(feed, engine.queue, now), 0)
    out.add(
        "netcorenoc_traps_classified_total", "counter", "Traps classified.", report["classified"]
    )
    for over in ("over_target", "over_limit"):
        out.add(
            f"netcorenoc_traps_{over}_total",
            "counter",
            f"Traps classified later than the KPI's {over.split('_')[1]}.",
            report[over],
        )
    out.add(
        "netcorenoc_traps_dropped_total",
        "counter",
        "Traps no buffer could take.",
        engine.dropped_provider(),
    )
    out.add(
        "netcorenoc_classification_oldest_wait_seconds",
        "gauge",
        "How long the oldest trap not yet classified has waited.",
        report["oldest_wait_s"],
    )
    out.add(
        "netcorenoc_classification_p95_seconds",
        "gauge",
        "95th percentile of trap-to-decision latency.",
        report["p95_s"],
    )
    if feed is not None:
        disk = feed.disk()
        out.add(
            "netcorenoc_spool_backlog", "gauge", "Traps spooled, not yet classified.", feed.backlog
        )
        out.add(
            "netcorenoc_spool_bytes", "gauge", "Bytes the spool holds on disk.", disk.get("bytes")
        )
        out.add(
            "netcorenoc_spool_max_bytes", "gauge", "The spool's size limit.", disk.get("max_bytes")
        )
        out.add(
            "netcorenoc_spool_refusing",
            "gauge",
            "1 while the spool refuses writes.",
            1 if disk.get("error") else 0,
        )
        out.add(
            "netcorenoc_spool_replayed_total",
            "counter",
            "Records classified again after the database lost their commit.",
            feed.replayed,
        )
        out.add(
            "netcorenoc_spool_dead_lettered_total",
            "counter",
            "Records set aside as unclassifiable.",
            feed.dead_lettered + feed.invalid,
        )
    status = ctx.store.failover_status()
    out.add("netcorenoc_db_hosts", "gauge", "Database hosts in the URL.", len(status["hosts"]))
    out.add(
        "netcorenoc_db_reconnects_total",
        "counter",
        "Times the writer's connection was replaced.",
        status["reconnects"],
    )
    out.add(
        "netcorenoc_db_primary_switches_total",
        "counter",
        "Times the writer reconnected to a different host.",
        status["switches"],
    )
    out.add(
        "netcorenoc_db_writer_cut_total",
        "counter",
        "Times the writer was cut from a server another host had replaced as primary.",
        status["fenced"],
    )
    snapshot = watch.last
    server = (snapshot.get("database") or {}).get("server") or {}
    if "standby" in server:
        out.add(
            "netcorenoc_db_standby",
            "gauge",
            "1 when the database answered as a standby.",
            1 if server["standby"] else 0,
        )
    for kind, run in sorted((snapshot.get("backups") or {}).get("last_good", {}).items()):
        out.add(
            "netcorenoc_backup_last_success_timestamp_seconds",
            "gauge",
            "When the newest successful backup, drill or key check of each kind finished.",
            run["finished_at"],
            kind=kind,
        )
    for check in snapshot.get("checks", []):
        out.add(
            "netcorenoc_availability_check",
            "gauge",
            "Each availability check, labelled with its current state.",
            1,
            check=check["key"],
            state=check["state"],
        )
    for broker in snapshot.get("brokers", []):
        out.add(
            "netcorenoc_broker_last_trap_timestamp_seconds",
            "gauge",
            "When each broker's network last sent a trap.",
            broker.get("last_trap"),
            broker_id=broker["id"],
        )
    if snapshot:
        out.add(
            "netcorenoc_availability_refreshed_timestamp_seconds",
            "gauge",
            "When the availability checks last ran.",
            snapshot.get("at"),
        )
    return out.text()


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register `GET /api/metrics` on `app`."""
    security, scope_for, watch = ctx.security, ctx.scope_for, ctx.availability
    route = DeclaredRoutes(app)

    @route.get("/api/metrics", response_class=Response)
    async def metrics(request: Request, principal: auth.Principal = Depends(security)) -> Response:
        if not (await scope_for(principal)).unrestricted:
            out = Exposition()
            out.add("netcorenoc_info", "gauge", "This appliance's version.", 1, version=__version__)
            out.add("netcorenoc_scoped", "gauge", "1: a scoped principal; totals withheld.", 1)
            return Response(out.text(), media_type=CONTENT_TYPE)
        watch.probes.saw(request)
        return Response(collect(ctx, time.time()), media_type=CONTENT_TYPE)

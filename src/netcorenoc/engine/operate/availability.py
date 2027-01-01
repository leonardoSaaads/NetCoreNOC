"""Availability, watched from inside: what would stop traps being classified, said before it does.

ADR #540, phase 1 of `docs/plans/high-availability.md`. The appliance already restarts what crashes
and answers `/healthz` and `/readyz`; what it could not say is whether it **could be recovered**
and whether anyone **outside** is watching. Each check below is one question an operator asks
before an outage, answered from what the appliance can see, with one state:

* ``ok`` — nothing to do; ``warn`` — act now, and the sentence says what (it is also a warning on
  the banner, for an unrestricted reader, ADR #522); ``off`` — not set up, a gap Config →
  Availability names without a banner; ``unknown`` — the appliance could not tell (the database
  did not answer).

The checks are disk and spool against their thresholds; the newest good backup and restore drill
against their ages; WAL archiving or a ``pg_receivewal`` slot for point-in-time recovery; the
failover set-up (the URL's hosts, the server's role, its standbys); an outside monitor's last call;
each broker's silence; where people sign in through an identity provider, the super admin's
emergency access (ADR #574); and the customers' plugins, when one keeps failing (ADR #580).
:meth:`Availability.refresh` runs once a minute under the supervisor, and on demand when the screen
asks; the banner reads the last result and never waits for one.
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from netcorenoc.crosscutting.process import hostnet
from netcorenoc.engine.operate import availdb, breakglass, takeover, trapsources
from netcorenoc.engine.operate.availdb import age as _age
from netcorenoc.engine.operate.availdb import check as _check
from netcorenoc.engine.operate.availplugins import check_plugins
from netcorenoc.store import STORAGE_ERRORS
from netcorenoc.store.upkeep.availability import BOUNDS, DEFAULT_THRESHOLDS, THRESHOLDS_KEY
from netcorenoc.store.upkeep.availability import merged_thresholds as _merged

if TYPE_CHECKING:
    from netcorenoc.engine.operate.engine import Engine
    from netcorenoc.engine.operate.resources import ResourceSampler

__all__ = ["REFRESH_EVERY_S", "Availability", "ProbeLog", "save_thresholds", "thresholds"]

log = logging.getLogger("netcorenoc")

REFRESH_EVERY_S = 60.0
#: A standby seen within this long is waiting (ADR #542).
SEEN_S = 3 * takeover.REPORT_EVERY_S
#: What an outside monitor calls. A call from this host itself (the container's own health check)
#: is not an outside view, and is not counted.
PROBED = ("/healthz", "/readyz", "/api/metrics")


async def thresholds(store: Any) -> dict[str, float]:
    """The thresholds an admin set, over the defaults."""
    return _merged(await store.get_meta(THRESHOLDS_KEY))


async def save_thresholds(store: Any, values: dict[str, float]) -> dict[str, float]:
    """Store ``values`` over the current thresholds (in the caller's transaction); the result."""
    merged = _merged(json.dumps({**await thresholds(store), **values}))
    await store.set_meta(THRESHOLDS_KEY, json.dumps(merged, sort_keys=True))
    return merged


@dataclass
class ProbeLog:
    """When an outside monitor last called each probe, and from where (shown to admins only)."""

    seen: dict[str, dict[str, Any]] = field(default_factory=dict)

    def record(self, path: str, client: str | None, now: float | None = None) -> None:
        if path not in PROBED or client is None or _local(client):
            return
        entry = self.seen.setdefault(path, {"count": 0})
        entry.update(last_at=time.time() if now is None else now, last_from=client)
        entry["count"] += 1

    def saw(self, request: Any) -> None:
        """A request to one of :data:`PROBED` (a Starlette request, or anything shaped like one)."""
        self.record(request.url.path, request.client.host if request.client else None)

    def last(self) -> float | None:
        stamps = [float(e["last_at"]) for e in self.seen.values()]
        return max(stamps) if stamps else None


def _local(client: str) -> bool:
    try:
        return ipaddress.ip_address(client).is_loopback
    except ValueError:
        return client in ("localhost", "testclient")


class Availability:
    """The checks, their last result, and the outside probes seen (one per process)."""

    def __init__(
        self,
        engine: Engine,
        resources: ResourceSampler | None = None,
        clock: Callable[[], float] = lambda: time.time(),  # read per call: a frozen clock holds
        database: availdb.CloudNativePG | None = None,  # on Kubernetes, the chart's (ADR #542)
        standbys: tuple[str, ...] = (),  # the other pods of the chart's StatefulSet
    ) -> None:
        self.engine, self.database, self.standbys = engine, database, standbys
        self.store = engine.store
        self.resources = resources
        self.clock = clock
        self.probes = ProbeLog()
        self.platform = hostnet.platform_networks()  # ADR #546: a trap from one is no device's
        self.last: dict[str, Any] = {}
        self.refreshed_at = 0.0

    def warnings(self) -> list[str]:
        """The checks in ``warn`` at the last refresh: what the banner shows."""
        return [c["detail"] for c in self.last.get("checks", []) if c["state"] == "warn"]

    async def loop(self) -> None:
        """Refresh every minute; a database that does not answer is a check, not a crash."""
        while True:
            await self.refresh()
            await asyncio.sleep(REFRESH_EVERY_S)

    async def refresh(self) -> dict[str, Any]:
        now = self.clock()
        error: str | None = None
        limits, runs, good, brokers, role = dict(DEFAULT_THRESHOLDS), [], {}, [], None
        sources: list[dict[str, Any]] = []
        emergency: dict[str, Any] | None = None
        plugins: list[dict[str, Any]] = []
        instances: list[dict[str, Any]] = []
        try:
            async with self.store.reading():
                limits = await thresholds(self.store)
                runs = await self.store.backup_runs(20)
                good = await self.store.last_good_runs()
                brokers = await self.store.broker_intakes()
                role = await self.store.database_role()
                sources = await self.store.recent_trap_sources(now - trapsources.WINDOW_S)
                emergency = await breakglass.read(self.store)
                plugins = await self.store.plugins_health()
                instances = await self.store.instances()
        except STORAGE_ERRORS as exc:
            error = type(exc).__name__
        failover = self.store.failover_status()
        cluster = await self.database.read() if self.database is not None else None
        checks = [
            self._probe(limits, now),
            self._disk(limits),
            self._spool(limits),
            *self._backups(limits, good, now, error, cluster),
            availdb.archive(role, error),
            availdb.failover(failover, role, error, now, cluster),
            *self._standby(instances, error),
            *self._brokers(brokers, now),
            trapsources.check_sources(sources, self.platform),
            *breakglass.check_access(emergency, now),
            *check_plugins(plugins, now),
        ]
        self.last = {
            "at": now,
            "checks": checks,
            "thresholds": limits,
            "defaults": DEFAULT_THRESHOLDS,
            "bounds": {k: list(v) for k, v in BOUNDS.items()},
            "database": {"failover": failover, "server": role, "error": error, "cluster": cluster},
            "backups": {"last_good": good, "recent": runs},
            "probes": self.probes.seen,
            "brokers": brokers,
        }
        self.refreshed_at = now
        return self.last

    # -- the checks ---------------------------------------------------------------------------

    def _standby(self, instances: list[dict[str, Any]], error: str | None) -> list[dict[str, Any]]:
        """Whether a pod of the chart waits to take over (ADR #623): with none, the next fault of
        this one stops everything, and until now only the picture's empty place said so."""
        if not self.standbys or error:
            return []
        seen = {i["name"] for i in instances if i["role"] == "standby" and i["seen_s"] < SEEN_S}
        waiting = [name for name in self.standbys if name in seen]
        if waiting:
            detail = f"{' and '.join(waiting)} waiting to take over."
            return [_check("standby", "ok", "Standby", detail)]
        names = " or ".join(self.standbys)
        detail = f"None is waiting: if this leader stops, so do the traps, until {names} is back."
        return [_check("standby", "warn", "Standby", detail)]

    def _probe(self, limits: dict[str, float], now: float) -> dict[str, Any]:
        last, limit = self.probes.last(), limits["probe_max_age_s"]
        label = "Outside monitor"
        if not limit:
            seen = f"last call {_age(now - last)} ago" if last else "never called from outside"
            return _check("probe", "off", label, f"Not expected (no threshold set); {seen}.")
        if last is None or now - last > limit:
            when = "has never called" if last is None else f"last called {_age(now - last)} ago"
            return _check(
                "probe",
                "warn",
                label,
                f"No outside monitor has checked /readyz within {_age(limit)}: it {when}. If this "
                "appliance stops, nobody outside will know (docs/runbook.md, monitoring).",
            )
        return _check("probe", "ok", label, f"Last outside call {_age(now - last)} ago.")

    def _disk(self, limits: dict[str, float]) -> dict[str, Any]:
        pct = self.resources.snapshot().get("disk_pct") if self.resources is not None else None
        label, limit = "Data disk", limits["disk_pct"]
        if pct is None:
            return _check("disk", "unknown", label, "Not measured on this host.")
        if limit and pct >= limit:
            return _check(
                "disk",
                "warn",
                label,
                f"The data filesystem is {pct:.0f}% full (warning at {limit:.0f}%): the spool, the "
                "vault and the logs live there. Free space or grow the volume before the spool "
                "refuses traps.",
                value=pct,
            )
        return _check("disk", "ok", label, f"{pct:.0f}% used.", value=pct)

    def _spool(self, limits: dict[str, float]) -> dict[str, Any]:
        feed, label = self.engine.feed, "Trap spool"
        disk = feed.disk() if hasattr(feed, "disk") else {}
        used, cap = disk.get("bytes"), disk.get("max_bytes")
        if not used and not cap:
            return _check("spool", "unknown", label, "No spool in this process.")
        pct = 100.0 * float(used or 0) / float(cap or 1)
        limit = limits["spool_pct"]
        if disk.get("error") or (limit and pct >= limit):
            return _check(
                "spool",
                "warn",
                label,
                f"The trap spool holds {pct:.0f}% of its {float(cap or 0) / 2**20:.0f} MB limit: "
                "the engine is behind or the database is slow. At the limit new traps are "
                "refused.",
                value=pct,
            )
        return _check("spool", "ok", label, f"{pct:.1f}% of its limit.", value=pct)

    def _backups(
        self,
        limits: dict[str, float],
        good: dict[str, Any],
        now: float,
        error: str | None,
        cluster: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        if error:
            unknown = "The database did not answer."
            return [
                _check("backup", "unknown", "Backups", unknown),
                _check("drill", "unknown", "Restore drill", unknown),
            ]
        out = []
        # On Kubernetes, also the plugin's newest base backup of this cluster (availdb says why).
        plugin = (cluster or {}).get("backup") or {}
        stamps = [float(good[k]["finished_at"]) for k in ("backup", "base_backup") if k in good]
        newest = max(
            [*stamps, *([plugin["last_at"]] if plugin.get("last_at") else [])], default=None
        )
        limit = limits["backup_max_age_h"] * 3600
        if not limit:
            out.append(_check("backup", "off", "Backups", "Not checked (no threshold set)."))
        elif newest is None or now - newest > limit:
            since = (
                "No successful backup is recorded"
                if newest is None
                else (f"The last successful backup finished {_age(now - newest)} ago")
            )
            hint = (
                f"Check the ScheduledBackup and ObjectStore {plugin.get('store')} (server "
                f"{plugin.get('server')}; docs/runbook.md, Kubernetes)."
                if plugin
                else "Run `netcorenoc backup`, or check the backup service (docs/runbook.md)."
            )
            out.append(
                _check(
                    "backup", "warn", "Backups", f"{since} (expected every {_age(limit)}). {hint}"
                )
            )
        else:
            out.append(_check("backup", "ok", "Backups", f"Last good {_age(now - newest)} ago."))
        drill = good.get("restore_drill")
        limit = limits["drill_max_age_d"] * 86_400
        if not limit:
            out.append(_check("drill", "off", "Restore drill", "Not checked (no threshold set)."))
        elif drill is None or now - float(drill["finished_at"]) > limit:
            since = (
                "No restore has been rehearsed"
                if drill is None
                else (
                    f"The last restore was rehearsed {_age(now - float(drill['finished_at']))} ago"
                )
            )
            out.append(
                _check(
                    "drill",
                    "warn",
                    "Restore drill",
                    f"{since}: a backup never restored is a hope. Restore on a fresh host, time "
                    "it and record it (docs/runbook.md).",
                )
            )
        else:
            took = float(drill["finished_at"]) - float(drill["started_at"])
            out.append(
                _check(
                    "drill",
                    "ok",
                    "Restore drill",
                    f"Rehearsed {_age(now - float(drill['finished_at']))} ago; took {_age(took)}.",
                    took_s=took,
                )
            )
        return out

    def _brokers(self, brokers: list[dict[str, Any]], now: float) -> list[dict[str, Any]]:
        out = []
        for b in brokers:
            name, limit = b["name"], b.get("silence_alert_s")
            if b.get("proxy_dropped"):
                out.append(
                    _check(
                        f"broker:{b['id']}",
                        "warn",
                        f"Broker {name}",
                        f"The proxy of broker {name} dropped {b['proxy_dropped']} trap(s): its "
                        "disk buffer was full while its link was down. Grow its spool.",
                    )
                )
                continue
            if not b["enabled"] or not limit:
                continue
            last = b.get("last_trap")
            if last is None or now - float(last) > float(limit):
                when = (
                    "has never sent a trap"
                    if last is None
                    else (f"sent no trap for {_age(now - float(last))}")
                )
                out.append(
                    _check(
                        f"broker:{b['id']}",
                        "warn",
                        f"Broker {name}",
                        f"Broker {name}'s network {when} (alert after {_age(float(limit))}): a "
                        "link, a proxy or a device's trap settings may have changed.",
                    )
                )
        return out

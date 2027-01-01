"""The database's checks: point-in-time recovery, failover, and CloudNativePG's view of both.

ADRs #540 and #542; :class:`~netcorenoc.engine.operate.availability.Availability` runs them with
the rest. The server answers for itself (its role, its standbys, its archiver, its slots). On
Kubernetes the chart's database is a CloudNativePG cluster, and the server cannot tell the whole
story: the operator moves the primary and its ``-rw`` Service with it, so the one host the
appliance knows follows a failover; and the Barman Cloud plugin takes the backups, which no
``backup_run`` row records. :class:`CloudNativePG` reads both from the API, as the chart's Role
allows and no more: ``get`` on that ``Cluster`` and on its ``ObjectStore``, by name.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import TYPE_CHECKING, Any

from netcorenoc.crosscutting.process.kube import Kube, KubeError

if TYPE_CHECKING:
    from netcorenoc.crosscutting.process.settings import Settings

__all__ = ["SWITCH_SHOWN_S", "CloudNativePG", "age", "archive", "check", "failover"]

#: A switch of primary is shown on the banner for a day, then only on the screen.
SWITCH_SHOWN_S = 86_400.0
PLUGIN = "barman-cloud.cloudnative-pg.io"
HEALTHY = "Cluster in healthy state"
_INSTANCE = re.compile(r"[a-z0-9][a-z0-9.-]{0,251}-\d{1,9}")


def check(key: str, state: str, label: str, detail: str, **extra: Any) -> dict[str, Any]:
    return {"key": key, "state": state, "label": label, "detail": detail, **extra}


def age(seconds: float) -> str:
    if seconds < 7200:
        return f"{round(seconds / 60)} min"
    if seconds < 172_800:
        return f"{round(seconds / 3600)} h"
    return f"{round(seconds / 86_400)} days"


def _epoch(text: Any) -> float | None:
    try:
        return datetime.fromisoformat(str(text)).timestamp() if text else None
    except ValueError:
        return None


def _set_aside(cluster: dict[str, Any]) -> list[str]:
    """The replicas the operator stopped because they hold writes the primary does not: promoted
    past them, it can never stream to them again (CloudNativePG 1.31, `ReplicasDiverged`)."""
    conditions = (cluster.get("status") or {}).get("conditions") or []
    if not any(c.get("reason") == "ReplicasDiverged" for c in conditions):
        return []
    notes = (cluster.get("metadata") or {}).get("annotations") or {}
    try:
        names = json.loads(notes.get("cnpg.io/fencedInstances") or "[]")
    except ValueError:
        return []
    return [n for n in names if isinstance(n, str) and _INSTANCE.fullmatch(n)]


class CloudNativePG:
    """The cluster the chart created (``NETCORENOC_KUBE_DATABASE``), read once per refresh."""

    def __init__(self, kube: Kube, cluster: str) -> None:
        self.kube, self.cluster = kube, cluster

    @classmethod
    def from_settings(cls, settings: Settings) -> CloudNativePG | None:
        """The chart's cluster, on Kubernetes; ``None`` elsewhere, or with no cluster named."""
        cluster = settings.kube_database
        kube = Kube.from_environment(settings.kube_pods) if cluster else None
        return cls(kube, cluster) if kube is not None else None

    async def read(self) -> dict[str, Any]:
        """The cluster's state and its newest backup; an ``error`` where the API refused."""
        out: dict[str, Any] = {"cluster": self.cluster, "error": None, "backup": None}
        try:
            cluster = await self.kube.custom("postgresql.cnpg.io/v1", "clusters", self.cluster)
        except KubeError as exc:
            return {**out, "error": str(exc)[:300]}
        status = cluster.get("status") or {}
        out.update(
            phase=str(status.get("phase") or ""),
            instances=int(status.get("instances") or 0),
            ready=int(status.get("readyInstances") or 0),
            primary=str(status.get("currentPrimary") or ""),
            diverged=_set_aside(cluster),
            namespace=self.kube.namespace,
        )
        plugins = (cluster.get("spec") or {}).get("plugins") or []
        plugin = next((p for p in plugins if p.get("name") == PLUGIN), None)
        if plugin is None:
            return out  # no backups through the plugin: the recorded runs alone count
        params = plugin.get("parameters") or {}
        server = str(params.get("serverName") or self.cluster)
        backup: dict[str, Any] = {"store": params.get("barmanObjectName"), "server": server}
        try:
            store = await self.kube.custom(
                "barmancloud.cnpg.io/v1", "objectstores", str(backup["store"])
            )
        except KubeError as exc:
            out["backup"] = {**backup, "error": str(exc)[:300], "last_at": None}
            return out
        # The plugin keeps each server's window apart: a new serverName starts with none.
        window = ((store.get("status") or {}).get("serverRecoveryWindow") or {}).get(server) or {}
        out["backup"] = {
            **backup,
            "error": None,
            "last_at": _epoch(window.get("lastSuccessfulBackupTime")),
            "first_point_at": _epoch(window.get("firstRecoverabilityPoint")),
        }
        return out


def archive(role: dict[str, Any] | None, error: str | None) -> dict[str, Any]:
    label = "Point-in-time recovery"
    if role is None:
        return check("archive", "unknown", label, f"The database did not answer ({error}).")
    archiver = role.get("archiver") or {}
    slots = [s for s in role.get("slots") or [] if s.get("type") == "physical"]
    lost = [s["name"] for s in slots if s.get("wal_status") == "lost"]
    if lost:
        return check(
            "archive",
            "warn",
            label,
            f"Replication slot {', '.join(lost)} has lost WAL: the archive or standby it feeds "
            "has a gap, and point-in-time recovery stops before it. Take a new base backup.",
        )
    archiving = role.get("archive_mode") in ("on", "always")
    failing = (archiver.get("last_failed_at") or 0) > (archiver.get("last_archived_at") or 0)
    if archiving and failing:
        return check(
            "archive",
            "warn",
            label,
            "WAL archiving is failing: the newest segments are not being kept, so a restore "
            "would stop at the last archived one. Check archive_command and its storage.",
        )
    # A standby's slot keeps WAL for the standby, not for a restore: only a receiver's counts.
    receiving = [s["name"] for s in slots if s.get("active") and s.get("receiver")]
    if archiving or receiving:
        how = "archive_command" if archiving else f"WAL receiver on slot {', '.join(receiving)}"
        return check("archive", "ok", label, f"WAL is kept ({how}).")
    idle = [s["name"] for s in slots if not s.get("active")]
    if idle:
        return check(
            "archive",
            "warn",
            label,
            f"Slot {', '.join(idle)} is kept but nothing streams from it: until the WAL "
            "receiver is back, a restore stops at its last segment. Check the backup service.",
        )
    return check(
        "archive",
        "off",
        label,
        "No WAL is archived and no WAL receiver is connected: a restore returns to the last "
        "backup, not to a moment. Set up the backup service (deploy/backup).",
    )


def _synchronous(role: dict[str, Any], sync: list[dict[str, Any]]) -> str:
    """How many standbys are synchronous, and how many a commit waits for. Under a quorum
    (``ANY 1 (a, b)``, CloudNativePG's) both read as synchronous, yet one reply releases the
    commit: two named alone overstated what one more failure costs."""
    names = str(role.get("synchronous_standby_names") or "")
    wait = re.match(r"\s*(?:(?:ANY|FIRST)\s+)?(\d+)\s*\(", names, re.IGNORECASE)
    if wait is None or len(sync) < 2:
        return f"{len(sync)} synchronous"
    return f"{len(sync)} synchronous, a commit waits for {wait[1]} of them"


def _operator(db: dict[str, Any], sync: str, monitor: bool) -> tuple[str, str]:
    """The failover check as CloudNativePG reports the cluster (ADR #542)."""
    name, ready, total = db["cluster"], db.get("ready", 0), db.get("instances", 0)
    if db.get("error"):
        return "unknown", f"CloudNativePG's cluster {name} could not be read: {db['error']}."
    if total < 2:
        return "off", (
            f"CloudNativePG's cluster {name} has one instance: a lost one is an outage until "
            "it is rebuilt (database.cnpg.instances)."
        )
    if aside := db.get("diverged"):
        return "warn", (
            f"{' and '.join(aside)} holds writes that {db.get('primary')} does not, from before it "
            "was promoted, and was stopped. Save what it has if it matters, then rebuild it."
        )
    if db.get("phase") != HEALTHY or ready < total:
        return "warn", (
            f"CloudNativePG's cluster {name}: {ready} of {total} instances ready "
            f"({db.get('phase') or 'no phase'}), primary {db.get('primary')}. Until it is whole, "
            "one more failure can stop commits or lose the synchronous replica."
        )
    detail = (
        f"CloudNativePG: {ready} of {total} instances ready, primary {db.get('primary')}; its -rw "
        "Service follows a failover."
    )
    return "ok", f"{detail} Standbys: {sync}." if monitor else detail


def failover(
    status: dict[str, Any],
    role: dict[str, Any] | None,
    error: str | None,
    now: float,
    db: dict[str, Any] | None = None,
) -> dict[str, Any]:
    label, hosts = "Database failover", status.get("hosts") or []
    if role is None:
        return check("failover", "unknown", label, f"The database did not answer ({error}).")
    if role.get("standby"):
        return check(
            "failover",
            "warn",
            label,
            f"The database server {status.get('server')} is a standby (read-only): nothing "
            "can be classified until the appliance reaches the primary.",
        )
    switched = status.get("switched_at")
    if switched and now - float(switched) < SWITCH_SHOWN_S:
        return check(
            "failover",
            "warn",
            label,
            f"The database primary changed to {status.get('server')} (was "
            f"{status.get('previous')}) {age(now - float(switched))} ago. Check the old "
            "primary rejoined as a standby.",
        )
    replicas = [r for r in role.get("replicas") or [] if r.get("replays", True)]  # no receiver
    sync = [r for r in replicas if r.get("sync_state") in ("sync", "quorum")]
    if db is not None:
        state, detail = _operator(db, _synchronous(role, sync), bool(role.get("monitor")))
        if not (aside := db.get("diverged")):
            return check("failover", state, label, detail)
        # The one fix that needs what the operator said: which instance, of which cluster.
        again = f"kubectl cnpg destroy -n {db['namespace']} {db['cluster']} {aside[0]}"
        fix = {"label": f"Rebuild {aside[0]}", "copy": again}
        return check("failover", state, label, detail, fix=fix)
    if len(hosts) < 2:
        return check(
            "failover",
            "off",
            label,
            "One database host: a server lost is an outage until it is restored. A standby "
            "and a multi-host URL let the appliance follow a failover (docs/configure.md).",
        )
    if not replicas:
        return check(
            "failover",
            "warn",
            label,
            f"{len(hosts)} database hosts are configured but no standby is streaming from the "
            "primary: a failover now has nowhere to go.",
        )
    detail = f"{len(replicas)} standby(s) streaming, {_synchronous(role, sync)}."
    if not sync and role.get("monitor"):
        detail += " Without a synchronous standby a failover can lose the last commits."
    return check("failover", "ok", label, detail)

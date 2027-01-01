"""Where the appliance runs, as Config → Availability draws it (ADR #556).

One picture for each way the appliance is deployed, built only from what it can see:

* **Kubernetes** (k3s or any other distribution) — the cluster, its nodes, and on each node the
  release's pods with their containers: the appliance's StatefulSet (``leader``/``standby``, its
  own role label) and the CloudNativePG cluster's instances (``primary``/``replica``), or, with
  ``database.mode: external``, the server it writes to, on no node (ADR #576). The pods are
  listed by label in the release's namespace; the nodes come from a read-only ``ClusterRole``
  (``rbac.nodes`` in the chart). Without it the nodes are named from the pods and their health is
  unknown — said so, never drawn as healthy.
* **Containers** (Docker Compose) and **a host** (systemd) — no API to ask: the appliance itself,
  any other instance on the schema (``appliance_instance``), the database server it writes to,
  and what streams from that server (``pg_stat_replication``): the backup service's WAL receiver,
  or a standby database.

Both carry **links**, the relations the screen draws as lines: the leader writes to the primary,
the primary streams to each replica and to the backup. Nothing here holds a secret: a pod's
environment, its volumes and its annotations are never read into the picture.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from netcorenoc import __version__
from netcorenoc.crosscutting.process.kube import (
    CONTAINER,
    ROLE_LABEL,
    Kube,
    KubeError,
    cpu_m,
    memory_mib,
)

__all__ = ["DATABASE_POD", "cluster_view", "container_view", "platform"]

#: What CloudNativePG labels an instance's pod with (its Jobs carry the cluster label too).
DATABASE_POD = {"cnpg.io/podRole": "instance"}
DATABASE_ROLES = ("cnpg.io/instanceRole", "role")
#: The appliance pod's labels the release's other pods are found by (`netcorenoc.selector`).
SELECTOR = ("app.kubernetes.io/name", "app.kubernetes.io/instance", "app.kubernetes.io/component")
PRESSURES = ("MemoryPressure", "DiskPressure", "PIDPressure", "NetworkUnavailable")
#: Application names a WAL receiver streams with: the backup service (`deploy/backup`).
RECEIVERS = ("netcorenoc-backup", "pg_receivewal")


def platform(root: Path = Path("/")) -> str:
    """``containers`` inside Docker or Podman, ``host`` otherwise (Kubernetes is asked first)."""
    marks = (root / ".dockerenv", root / "run" / ".containerenv")
    return "containers" if any(mark.exists() for mark in marks) else "host"


def _epoch(text: Any) -> float | None:
    try:
        return datetime.fromisoformat(str(text)).timestamp() if text else None
    except ValueError:
        return None


def _true(conditions: list[dict[str, Any]] | None, kind: str) -> bool | None:
    found = next((c for c in conditions or [] if c.get("type") == kind), None)
    return None if found is None else found.get("status") == "True"


def _unplaced(conditions: list[dict[str, Any]] | None) -> str:
    """Why no node takes the pod, in the scheduler's words; empty once one has."""
    for c in conditions or []:
        if c.get("type") == "PodScheduled" and c.get("status") == "False":
            return str(c.get("message") or c.get("reason") or "")[:300]
    return ""


def _image(ref: Any) -> str:
    """``repo/name:tag@sha256:…`` → ``name:tag``: what a reader recognises, without the digest."""
    text = str(ref or "").split("@", 1)[0]
    return text.rsplit("/", 1)[-1]


def _container(status: dict[str, Any]) -> dict[str, Any]:
    state = status.get("state") or {}
    now = next(iter(state), "unknown")
    last = (status.get("lastState") or {}).get("terminated") or {}
    return {
        "name": str(status.get("name") or ""),
        "image": _image(status.get("image")),
        "ready": bool(status.get("ready")),
        "state": now,
        "reason": str((state.get(now) or {}).get("reason") or ""),
        "restarts": int(status.get("restartCount") or 0),
        "last_reason": str(last.get("reason") or ""),
        "since": _epoch((state.get("running") or {}).get("startedAt")),
    }


def _pod(doc: dict[str, Any], kind: str) -> dict[str, Any]:
    meta, spec, status = doc.get("metadata") or {}, doc.get("spec") or {}, doc.get("status") or {}
    labels = meta.get("labels") or {}
    if kind == "appliance":
        role = labels.get(ROLE_LABEL)
    else:
        role = next((labels[k] for k in DATABASE_ROLES if labels.get(k)), None)
    main = CONTAINER if kind == "appliance" else "postgres"
    limits = next(
        (
            (c.get("resources") or {}).get("limits") or {}
            for c in spec.get("containers") or []
            if c.get("name") == main
        ),
        {},
    )
    return {
        "name": str(meta.get("name") or ""),
        "kind": kind,
        "role": role,
        "node": spec.get("nodeName"),
        "phase": str(status.get("phase") or ""),
        "ready": bool(_true(status.get("conditions"), "Ready")),
        "deleting": bool(meta.get("deletionTimestamp")),
        "waits_for": _unplaced(status.get("conditions")),
        "since": _epoch(status.get("startTime")),
        "cpu_m": cpu_m(limits.get("cpu")),
        "memory_mib": memory_mib(limits.get("memory")),
        "containers": [_container(c) for c in status.get("containerStatuses") or []],
    }


def _node(doc: dict[str, Any]) -> dict[str, Any]:
    meta, spec, status = doc.get("metadata") or {}, doc.get("spec") or {}, doc.get("status") or {}
    labels, info = meta.get("labels") or {}, status.get("nodeInfo") or {}
    conditions = status.get("conditions")
    allocatable = status.get("allocatable") or {}
    roles = sorted(
        key.split("/", 1)[1]
        for key in labels
        if key.startswith("node-role.kubernetes.io/") and key.split("/", 1)[1]
    )
    address = next(
        (a.get("address") for a in status.get("addresses") or [] if a.get("type") == "InternalIP"),
        None,
    )
    return {
        "name": str(meta.get("name") or ""),
        "ready": _true(conditions, "Ready"),
        "pressure": [kind for kind in PRESSURES if _true(conditions, kind)],
        "unschedulable": bool(spec.get("unschedulable")),
        "roles": roles,
        "os": str(info.get("osImage") or ""),
        "arch": str(info.get("architecture") or ""),
        "kubelet": str(info.get("kubeletVersion") or ""),
        "runtime": str(info.get("containerRuntimeVersion") or ""),
        "address": address,
        "cpu_m": cpu_m(allocatable.get("cpu")),
        "memory_mib": memory_mib(allocatable.get("memory")),
        "zone": labels.get("topology.kubernetes.io/zone"),
    }


def _links(pods: list[dict[str, Any]], replicas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The leader writes to the primary; the primary streams to each replica, synchronously or
    not as the server says (``pg_stat_replication``, by application name: the pod's name). One it
    does not list, or on a node that is gone, is streamed to by nobody."""
    sync = {str(r.get("name")): r.get("sync_state") for r in replicas}
    primary = next((p for p in pods if p["kind"] == "database" and p["role"] == "primary"), None)
    out: list[dict[str, Any]] = []
    if primary is None:
        return out
    for pod in pods:
        if pod["kind"] == "appliance" and pod["role"] == "leader":
            out.append({"from": pod["name"], "to": primary["name"], "kind": "writes"})
        elif pod["kind"] == "database" and pod["name"] != primary["name"]:
            if pod["lost"] or (sync and pod["name"] not in sync):
                continue
            state = sync.get(pod["name"])
            out.append(
                {"from": primary["name"], "to": pod["name"], "kind": "streams", "sync": state}
            )
    return out


async def cluster_view(
    kube: Kube,
    me: str,
    database: str | None,
    failover: dict[str, Any],
    role: dict[str, Any] | None,
) -> dict[str, Any]:
    """The cluster, its nodes and the release's pods on each; ``error`` names what was refused.
    With no CloudNativePG ``database``, the server is outside: a pod's shape, on no node."""
    errors: list[str] = []
    pods: list[dict[str, Any]] = []
    try:
        own = (await kube.pod(me)).get("metadata", {}).get("labels") or {}
        selector = {key: own[key] for key in SELECTOR if own.get(key)}
        pods += [_pod(d, "appliance") for d in await kube.labelled_pods(selector)]
        if database:
            labels = {"cnpg.io/cluster": database, **DATABASE_POD}
            pods += [_pod(d, "database") for d in await kube.labelled_pods(labels)]
        else:
            pods.append({**_server(failover, role), "external": True, "node": None})
    except KubeError as exc:
        errors.append(f"pods: {str(exc)[:200]}")
    try:
        nodes = [_node(d) for d in await kube.nodes()]
    except KubeError as exc:
        errors.append(f"nodes: {str(exc)[:200]}")
        names = sorted({p["node"] for p in pods if p["node"]})
        nodes = [{"name": n, "ready": None, "pressure": [], "roles": [], "os": ""} for n in names]
    gone = {n["name"] for n in nodes if n["ready"] is False}
    for pod in pods:  # what its node last said of it is no longer known to be true
        pod["lost"] = pod["node"] in gone
    kubelets = sorted({str(n.get("kubelet")) for n in nodes if n.get("kubelet")})
    version = kubelets[0] if kubelets else ""  # the oldest kubelet: what the cluster can rely on
    return {
        "platform": "kubernetes",
        "distribution": "k3s" if "+k3s" in version else ("kubernetes" if version else None),
        "version": version,
        "namespace": kube.namespace,
        "me": me,
        "nodes": sorted(nodes, key=lambda n: n["name"]),
        "pods": sorted(pods, key=lambda p: (p["node"] or "", p["kind"], p["name"])),
        "links": _links(pods, (role or {}).get("replicas") or []),
        "error": "; ".join(errors) or None,
    }


def _on_this_host(server: str) -> bool:
    """Whether the database's address only says "here": none, a socket's directory, a loopback."""
    host = server.rsplit(":", 1)[0].strip("[]") if server.count(":") == 1 else server.strip("[]")
    return not host or host.startswith("/") or host in ("localhost", "127.0.0.1", "::1")


def _server(failover: dict[str, Any], role: dict[str, Any] | None) -> dict[str, Any]:
    """The database server the appliance writes to, by the address it was given."""
    server = str(failover.get("server") or next(iter(failover.get("hosts") or []), "") or "")
    if server.endswith(":5432"):  # PostgreSQL's own port says nothing: the host, by its name
        server = server[: -len(":5432")].strip("[]")
    return {
        # A socket's directory or a loopback address says nothing to a reader: it is the server on
        # this host, by name.
        "name": "postgres" if _on_this_host(server) else server,
        "kind": "database",
        "role": None if role is None else ("standby" if role.get("standby") else "primary"),
        # "18.7 (Debian 18.7-1.pgdg13+5)" → "18.7": the packaging is not the server's version.
        "version": None if role is None else str(role.get("version") or "").split(" ", 1)[0],
        "ready": role is not None and not role.get("standby"),
    }


def container_view(
    *,
    me: str,
    instances: list[dict[str, Any]],
    failover: dict[str, Any],
    role: dict[str, Any] | None,
    where: str,
    led_since: float | None,
) -> dict[str, Any]:
    """The appliance, the others on its schema, its database and what streams from it."""
    items: list[dict[str, Any]] = [
        {
            "name": me,
            "kind": "appliance",
            "role": "leader",
            "version": __version__,
            "since": led_since,
            "ready": True,
        },
    ]
    for other in instances:
        if other.get("name") != me:
            items.append(
                {
                    "name": str(other["name"]),
                    "kind": "appliance",
                    "role": other.get("role"),
                    "version": other.get("version"),
                    "since": other.get("since"),
                    "ready": float(other.get("seen_s") or 1e9) < 30,
                }
            )
    database = _server(failover, role)
    items.append(database)
    links = [{"from": me, "to": database["name"], "kind": "writes"}]
    for replica in (role or {}).get("replicas") or []:
        name = str(replica.get("name") or "replica")
        kind = "backup" if name in RECEIVERS or not replica.get("replays") else "database"
        items.append(
            {
                "name": name,
                "kind": kind,
                "role": "receiver" if kind == "backup" else "replica",
                "ready": replica.get("state") == "streaming",
                "state": replica.get("state"),
            }
        )
        links.append(
            {
                "from": database["name"],
                "to": name,
                "kind": "streams",
                "sync": replica.get("sync_state"),
            }
        )
    return {"platform": where, "me": me, "containers": items, "links": links, "error": None}

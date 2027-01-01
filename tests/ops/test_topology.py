"""Where the appliance runs, as Settings → System → Availability draws it, and each check's fix
(ADR #556): `engine/operate/topology.py` and `engine/operate/availfix.py`, with the Kubernetes API
played by `kubefake` — pods listed by label, nodes read, nothing secret carried into the picture."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from kubefake import FakeApi, kube, pod
from netcorenoc.engine.operate import availfix, topology

SELECTOR = {
    "app.kubernetes.io/name": "netcorenoc",
    "app.kubernetes.io/instance": "noc",
    "app.kubernetes.io/component": "appliance",
}


def _appliance(name: str, role: str, node: str, ready: bool = True) -> dict[str, Any]:
    doc = pod(name)
    doc["metadata"]["labels"] = {**SELECTOR, "netcorenoc-role": role}
    doc["spec"]["nodeName"] = node
    doc["spec"]["containers"][0]["env"] = [{"name": "NETCORENOC_DB_URL", "value": "postgres://s"}]
    doc["status"].update(
        conditions=[{"type": "Ready", "status": "True" if ready else "False"}],
        startTime="2026-12-20T10:00:00Z",
    )
    doc["status"]["containerStatuses"][0].update(
        image="ghcr.io/x/netcorenoc:0.30.0@sha256:abc",
        ready=ready,
        restartCount=0 if ready else 4,
        state={"running": {"startedAt": "2026-12-20T10:00:05Z"}}
        if ready
        else {"waiting": {"reason": "CrashLoopBackOff"}},
        lastState={} if ready else {"terminated": {"reason": "OOMKilled"}},
    )
    return doc


def _database(name: str, role: str, node: str) -> dict[str, Any]:
    doc = pod(name)
    doc["metadata"]["labels"] = {
        "cnpg.io/cluster": "noc-db",
        "cnpg.io/podRole": "instance",
        "cnpg.io/instanceRole": role,
    }
    doc["spec"]["nodeName"] = node
    doc["spec"]["containers"][0]["name"] = "postgres"
    doc["status"]["conditions"] = [{"type": "Ready", "status": "True"}]
    doc["status"]["containerStatuses"][0].update(name="postgres", ready=True, state={"running": {}})
    return doc


def _node(name: str, os: str, ready: str = "True", kubelet: str = "v1.35.1+k3s1") -> dict[str, Any]:
    return {
        "metadata": {
            "name": name,
            "labels": {
                "node-role.kubernetes.io/control-plane": "true",
                "node-role.kubernetes.io/etcd": "true",
            },
        },
        "spec": {},
        "status": {
            "conditions": [
                {"type": "Ready", "status": ready},
                {"type": "MemoryPressure", "status": "False"},
                {"type": "DiskPressure", "status": "True" if ready == "False" else "False"},
            ],
            "nodeInfo": {
                "osImage": os,
                "architecture": "amd64",
                "kubeletVersion": kubelet,
                "containerRuntimeVersion": "containerd://2.1.4-k3s1",
            },
            "addresses": [
                {"type": "InternalIP", "address": f"10.0.0.{len(name)}"},
                {"type": "Hostname", "address": name},
            ],
            "allocatable": {"cpu": "4", "memory": "8048204Ki"},
        },
    }


def _cluster() -> FakeApi:
    api = FakeApi(
        _appliance("noc-0", "leader", "deb"),
        _appliance("noc-1", "standby", "rhel", ready=False),
        _database("noc-db-1", "primary", "ubu"),
        _database("noc-db-2", "replica", "deb"),
    )
    api.nodes = [
        _node("deb", "Debian GNU/Linux 13 (trixie)"),
        _node("rhel", "Red Hat Enterprise Linux 10.1", ready="False", kubelet="v1.35.0+k3s1"),
        _node("ubu", "Ubuntu 24.04.3 LTS"),
    ]
    return api


async def test_the_cluster_its_nodes_and_the_pods_on_each(tmp_path: Path) -> None:
    api = _cluster()
    role = {"replicas": [{"name": "noc-db-2", "sync_state": "quorum"}]}
    view = await topology.cluster_view(kube(api, tmp_path / "sa"), "noc-0", "noc-db", {}, role)
    assert view["platform"] == "kubernetes" and view["distribution"] == "k3s"
    assert view["version"] == "v1.35.0+k3s1", "the oldest kubelet is what the cluster relies on"
    assert view["error"] is None and view["namespace"] == "noc"
    nodes = {n["name"]: n for n in view["nodes"]}
    assert nodes["rhel"]["ready"] is False and nodes["rhel"]["pressure"] == ["DiskPressure"]
    assert nodes["deb"]["roles"] == ["control-plane", "etcd"]
    assert nodes["deb"]["cpu_m"] == 4000 and nodes["deb"]["memory_mib"] == 7860
    assert nodes["ubu"]["address"] == "10.0.0.3"
    pods = {p["name"]: p for p in view["pods"]}
    assert {n: (p["kind"], p["role"], p["node"]) for n, p in pods.items()} == {
        "noc-0": ("appliance", "leader", "deb"),
        "noc-1": ("appliance", "standby", "rhel"),
        "noc-db-1": ("database", "primary", "ubu"),
        "noc-db-2": ("database", "replica", "deb"),
    }
    broken = pods["noc-1"]["containers"][0]
    assert broken["image"] == "netcorenoc:0.30.0", "no registry, no digest"
    assert (broken["state"], broken["reason"], broken["restarts"], broken["last_reason"]) == (
        "waiting",
        "CrashLoopBackOff",
        4,
        "OOMKilled",
    )
    assert pods["noc-0"]["containers"][0]["since"] is not None and pods["noc-0"]["cpu_m"] == 1000
    assert view["links"] == [
        {"from": "noc-0", "to": "noc-db-1", "kind": "writes"},
        {"from": "noc-db-1", "to": "noc-db-2", "kind": "streams", "sync": "quorum"},
    ]
    assert "postgres://" not in str(view), "a pod's environment never reaches the picture"
    lists = [r.url for r in api.requests if r.url.path.endswith("/pods")]
    assert [r.query for r in lists] == [
        "labelSelector=app.kubernetes.io%2Fcomponent%3Dappliance%2C"
        "app.kubernetes.io%2Finstance%3Dnoc%2Capp.kubernetes.io%2Fname%3Dnetcorenoc&limit=100",
        "labelSelector=cnpg.io%2Fcluster%3Dnoc-db%2Ccnpg.io%2FpodRole%3Dinstance&limit=100",
    ]


async def test_what_a_lost_node_holds_is_not_drawn_as_running(tmp_path: Path) -> None:
    """ADR #623, seen on k3s with the leader's node off: the API goes on repeating what the node
    last said, so its containers were drawn running, and the primary streaming to a replica that
    nobody heard. A pod no node takes says why, in the scheduler's words."""
    api = _cluster()
    _, stopped = _appliance("noc-1", "standby", "rhel"), _database("noc-db-3", "replica", "rhel")
    api.pods["noc-db-3"] = stopped
    waiting = _database("noc-db-4", "replica", "deb")
    del waiting["spec"]["nodeName"]
    words = "0/3 nodes are available: 1 node(s) were unschedulable."
    waiting["status"]["conditions"] = [
        {"type": "PodScheduled", "status": "False", "reason": "Unschedulable", "message": words}
    ]
    api.pods["noc-db-4"] = waiting
    client = kube(api, tmp_path / "sa")
    for replicas in ([], [{"name": "noc-db-2", "sync_state": "quorum"}]):
        view = await topology.cluster_view(client, "noc-0", "noc-db", {}, {"replicas": replicas})
        pods = {p["name"]: p for p in view["pods"]}
        assert {name for name, p in pods.items() if p["lost"]} == {"noc-1", "noc-db-3"}
        assert pods["noc-db-4"]["waits_for"] == words and pods["noc-0"]["waits_for"] == ""
        to = {link["to"] for link in view["links"] if link["kind"] == "streams"}
        # A server that hides who it streams to (no `pg_monitor`) leaves the line, as before.
        assert to == ({"noc-db-2"} if replicas else {"noc-db-2", "noc-db-4"})


async def test_a_managed_database_is_drawn_outside_the_cluster(tmp_path: Path) -> None:
    """ADR #576: `database.mode: external` left the map without the server everything waits on."""
    api = FakeApi(_appliance("noc-0", "leader", "deb"))
    api.nodes = [_node("deb", "Debian GNU/Linux 13 (trixie)")]
    failover = {"server": "aws-0-us-east-1.pooler.supabase.com:5432"}
    client = kube(api, tmp_path / "sa")
    for role, ready in (({"standby": False, "version": "17.12"}, True), (None, False)):
        view = await topology.cluster_view(client, "noc-0", None, failover, role)
        server = next(p for p in view["pods"] if p["kind"] == "database")
        assert server["name"] == "aws-0-us-east-1.pooler.supabase.com" and server["external"]
        assert server["node"] is None and server["ready"] is ready
        writes = [{"from": "noc-0", "to": server["name"], "kind": "writes"}]
        assert view["links"] == (writes if ready else []) and view["error"] is None


async def test_without_leave_to_read_nodes_they_are_named_from_the_pods_and_unknown(
    tmp_path: Path,
) -> None:
    api = _cluster()
    api.forbidden.add("nodes")
    view = await topology.cluster_view(kube(api, tmp_path / "sa"), "noc-0", "noc-db", {}, None)
    assert [(n["name"], n["ready"]) for n in view["nodes"]] == [
        ("deb", None),
        ("rhel", None),
        ("ubu", None),
    ]
    assert view["error"].startswith("nodes: ") and "forbidden" in view["error"]
    assert view["distribution"] is None, "no kubelet read, no distribution claimed"


async def test_a_label_selector_is_checked_before_it_is_sent(tmp_path: Path) -> None:
    from netcorenoc.crosscutting.process.kube import KubeError

    client = kube(FakeApi(), tmp_path / "sa")
    for wrong in ({}, {"a,b": "c"}, {"name": "x,role=leader"}, {"name": "a b"}):
        try:
            await client.labelled_pods(wrong)
        except KubeError:
            continue
        raise AssertionError(f"{wrong!r} was sent")


def test_compose_draws_the_appliance_its_database_and_what_streams_from_it() -> None:
    role = {
        "standby": False,
        "version": "18.7 (Debian 18.7-1.pgdg13+5)",
        "replicas": [
            {"name": "netcorenoc-backup", "state": "streaming", "replays": False},
            {"name": "standby-1", "state": "streaming", "replays": True, "sync_state": "sync"},
        ],
    }
    view = topology.container_view(
        me="netcorenoc",
        instances=[
            {"name": "netcorenoc", "role": "leader", "seen_s": 1},
            {"name": "netcorenoc-b", "role": "standby", "seen_s": 90, "version": "0.30.0"},
        ],
        failover={"server": "/run/postgresql", "hosts": ["/run/postgresql"]},
        role=role,
        where="containers",
        led_since=1.0,
    )
    named = {c["name"]: c for c in view["containers"]}
    assert list(named) == [
        "netcorenoc",
        "netcorenoc-b",
        "postgres",
        "netcorenoc-backup",
        "standby-1",
    ]
    assert named["postgres"]["version"] == "18.7" and named["postgres"]["role"] == "primary"
    assert named["netcorenoc-b"]["ready"] is False, "not seen for 90 s"
    assert (named["netcorenoc-backup"]["kind"], named["netcorenoc-backup"]["role"]) == (
        "backup",
        "receiver",
    )
    assert named["standby-1"]["kind"] == "database"
    assert view["links"][0] == {"from": "netcorenoc", "to": "postgres", "kind": "writes"}
    assert {"from": "postgres", "to": "standby-1", "kind": "streams", "sync": "sync"} in view[
        "links"
    ]
    unreachable = topology.container_view(
        me="a",
        instances=[],
        failover={"hosts": ["db:5432"]},
        role=None,
        where="host",
        led_since=None,
    )
    database = unreachable["containers"][1]
    assert database["name"] == "db" and database["ready"] is False and database["role"] is None


def test_the_platform_is_read_from_the_container_runtime_s_mark(tmp_path: Path) -> None:
    assert topology.platform(tmp_path) == "host"
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / ".containerenv").write_text("")
    assert topology.platform(tmp_path) == "containers"


def _check(key: str, state: str) -> dict[str, Any]:
    return {"key": key, "state": state, "label": key, "detail": ""}


def test_each_check_that_is_not_ok_carries_the_one_fix_that_puts_it_right() -> None:
    keys = ("probe", "disk", "spool", "broker:7", "sources", "backup", "drill", "archive")
    rows = [_check(k, "warn") for k in keys] + [_check("failover", "off")]

    def fixes(where: str, backups: bool) -> dict[str, Any]:
        return {c["key"]: c.get("fix") for c in availfix.attach(rows, where, backups)}

    compose = fixes("containers", True)
    assert compose["probe"] == {"label": "Copy the address to monitor", "monitor": "/readyz"}
    assert compose["broker:7"]["go"] == "#/brokers/7/availability"
    assert compose["disk"]["go"] == "#/settings/retention"
    assert compose["backup"] == {"label": "Back up now", "act": "backup"}
    assert compose["drill"] == {"label": "Rehearse a restore", "act": "drill"}
    assert compose["archive"]["copy"] == "sudo netcorenoc restart backup"
    assert compose["failover"] is None, "a second database on Compose is not one click"
    k8s = fixes("kubernetes", False)
    assert k8s["backup"]["copy"] == availfix.OFF_CLUSTER == k8s["archive"]["copy"]
    assert k8s["drill"]["copy"] == "sudo netcorenoc restore-drill"
    assert k8s["failover"] == {"label": "Add a node", "copy": "sudo netcorenoc nodes add"}
    assert fixes("kubernetes", True)["backup"] == {"label": "Back up now", "act": "backup"}
    pod = "-n noc noc-0"
    attached = availfix.attach(rows, availfix.MANAGED, False, pod)
    managed: dict[str, Any] = {c["key"]: c.get("fix") for c in attached}
    assert managed["disk"] == k8s["disk"] and managed["probe"] == k8s["probe"]
    for key, kind in (("backup", "backup"), ("drill", "restore-drill")):
        command = managed[key]["copy"]
        assert command.startswith("kubectl exec -n noc noc-0 -c netcorenoc -- ")
        assert command.endswith(f"availability record --tool provider {kind}")
    assert managed["archive"] is managed["failover"] is None, "the provider's, not the installer's"
    host = fixes("host", True)
    assert host["backup"]["copy"].startswith("sudo systemctl start")
    assert host["archive"] is None
    calm = availfix.attach([_check("backup", "ok"), _check("disk", "unknown")], "containers", True)
    assert all("fix" not in c for c in calm), "OK, or unknown, carries no button"

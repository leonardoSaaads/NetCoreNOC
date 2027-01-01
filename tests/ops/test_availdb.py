"""CloudNativePG's view of the database, in the Availability checks (ADR #542).

The first install on the lab's cluster showed two checks wrong on Kubernetes: "Database failover"
said *one database host, not set up* although the operator's ``-rw`` Service follows the primary;
"Backups" said *no successful backup is recorded* although the Barman Cloud plugin had just taken
one — it records nothing in ``backup_run``. Both now read the ``Cluster`` and its ``ObjectStore``.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from kubefake import NAMESPACE, FakeApi, kube
from netcorenoc.crosscutting.process.kube import KubeError
from netcorenoc.engine.operate import availdb, availfix
from netcorenoc.engine.operate.availability import Availability
from netcorenoc.store.upkeep.availability import DEFAULT_THRESHOLDS

CLUSTER = f"/apis/postgresql.cnpg.io/v1/namespaces/{NAMESPACE}/clusters/noc-db"
STORE = f"/apis/barmancloud.cnpg.io/v1/namespaces/{NAMESPACE}/objectstores/noc-db-backup"
ROLE = {"standby": False, "monitor": True, "replicas": [{"sync_state": "quorum"}, {}]}


def _cluster(ready: int = 3, phase: str = availdb.HEALTHY, server: str = "") -> dict[str, Any]:
    params = {"barmanObjectName": "noc-db-backup", **({"serverName": server} if server else {})}
    return {
        "spec": {
            "plugins": [{"name": availdb.PLUGIN, "isWALArchiver": True, "parameters": params}]
        },
        "status": {
            "phase": phase,
            "instances": 3,
            "readyInstances": ready,
            "currentPrimary": "noc-db-2",
        },
    }


def _store(server: str = "noc-db") -> dict[str, Any]:
    window = {
        "firstRecoverabilityPoint": "2026-12-13T09:40:52Z",
        "lastSuccessfulBackupTime": "2026-12-13T09:44:58Z",
    }
    return {"status": {"serverRecoveryWindow": {server: window}}}


def _api(
    tmp_path: Path, cluster: dict[str, Any], store: dict[str, Any] | None = None
) -> tuple[FakeApi, availdb.CloudNativePG]:
    api = FakeApi()
    api.objects[CLUSTER] = cluster
    if store is not None:
        api.objects[STORE] = store
    return api, availdb.CloudNativePG(kube(api, tmp_path / "sa"), "noc-db")


def _checks(cluster: dict[str, Any], now: float) -> dict[str, dict[str, Any]]:
    watch = Availability(SimpleNamespace(store=None))  # type: ignore[arg-type]  # reads its input
    out = {c["key"]: c for c in watch._backups(dict(DEFAULT_THRESHOLDS), {}, now, None, cluster)}
    out["failover"] = availdb.failover({"hosts": ["noc-db-rw:5432"]}, ROLE, None, now, cluster)
    return out


async def test_a_healthy_cluster_follows_a_failover_and_its_plugin_backup_counts(
    tmp_path: Path,
) -> None:
    api, database = _api(tmp_path, _cluster(), _store())
    seen = await database.read()
    assert seen["ready"] == seen["instances"] == 3 and seen["primary"] == "noc-db-2"
    assert seen["backup"]["last_at"] == pytest.approx(1797155098.0)
    checks = _checks(seen, now=seen["backup"]["last_at"] + 3600)
    assert checks["failover"]["state"] == "ok"
    assert "-rw Service follows a failover" in checks["failover"]["detail"]
    assert "1 synchronous" in checks["failover"]["detail"]
    assert checks["backup"]["state"] == "ok"
    # Read-only, by name, with the pod's token: what the chart's Role grants and nothing else.
    assert [(r.method, r.url.path) for r in api.requests] == [("GET", CLUSTER), ("GET", STORE)]
    assert {r.headers["authorization"] for r in api.requests} == {"Bearer token-1"}


async def test_a_new_server_name_has_no_backup_until_one_is_taken(tmp_path: Path) -> None:
    """After a restore or a reinstall, the archive goes to a new folder: the old window is not this
    database's, and the check says where to look."""
    _, database = _api(tmp_path, _cluster(server="noc-db-2"), _store("noc-db"))
    seen = await database.read()
    assert seen["backup"]["server"] == "noc-db-2" and seen["backup"]["last_at"] is None
    backup = _checks(seen, now=1797155098.0)["backup"]
    assert backup["state"] == "warn"
    assert "ObjectStore noc-db-backup (server noc-db-2" in backup["detail"]


async def test_a_cluster_short_of_an_instance_warns(tmp_path: Path) -> None:
    _, database = _api(tmp_path, _cluster(ready=2, phase="Failing over"), _store())
    failover = _checks(await database.read(), now=1797155098.0)["failover"]
    assert failover["state"] == "warn"
    assert "2 of 3 instances ready (Failing over)" in failover["detail"]


async def test_a_replica_ahead_of_the_primary_is_named_with_what_rebuilds_it(
    tmp_path: Path,
) -> None:
    """ADR #623, seen on k3s: a node was restarting when the primary's was lost, the replica
    promoted was behind the other, and the operator stopped that one. *2 of 3 ready* did not say
    that it held writes nobody else has, nor that it never comes back by itself."""
    cluster = _cluster(ready=2)
    reason = {"type": "ReplicasHealthy", "status": "False", "reason": "ReplicasDiverged"}
    cluster["status"]["conditions"] = [reason]
    for fenced, named in (
        ('["noc-db-1"]', True),
        ('["*"]', False),  # all of them, by a person: nothing to rebuild
        ("not json", False),
    ):
        cluster["metadata"] = {"annotations": {"cnpg.io/fencedInstances": fenced}}
        _, database = _api(tmp_path, cluster, _store())
        failover = _checks(await database.read(), now=1797155098.0)["failover"]
        attached = availfix.attach([failover], "kubernetes", True)[0]
        assert failover["state"] == "warn"
        assert ("noc-db-1 holds writes that noc-db-2 does not" in failover["detail"]) is named
        assert (attached.get("fix") or {}).get("copy") == (
            f"kubectl cnpg destroy -n {NAMESPACE} noc-db noc-db-1" if named else None
        )


async def test_the_screen_says_when_nobody_waits_to_take_over() -> None:
    """ADR #623: with the standby away the next fault stops everything; only an empty place in
    the picture said so. Compose and one replica have no standby to miss."""
    watch = Availability(SimpleNamespace(store=None), standbys=("noc-1",))  # type: ignore[arg-type]
    seen = {"name": "noc-1", "role": "standby", "seen_s": 4.0}
    assert [c["state"] for c in watch._standby([seen], None)] == ["ok"]
    for instances in ([], [{**seen, "seen_s": 300.0}], [{**seen, "role": "leader"}]):
        (missing,) = watch._standby(instances, None)
        assert missing["state"] == "warn" and "noc-1 is back" in missing["detail"]
    assert watch._standby([], "TimeoutError") == [], "the database's own check says that one"
    assert Availability(SimpleNamespace(store=None))._standby([], None) == []  # type: ignore[arg-type]


async def test_a_refused_read_is_unknown_and_says_why(tmp_path: Path) -> None:
    api, database = _api(tmp_path, _cluster())
    api.forbidden.add("noc-db")
    seen = await database.read()
    assert seen["error"] and "forbidden" in seen["error"]
    assert _checks(seen, now=1797155098.0)["failover"]["state"] == "unknown"


async def test_nothing_but_a_name_reaches_the_path(tmp_path: Path) -> None:
    api = FakeApi()
    client = kube(api, tmp_path / "sa")
    for api_version, plural, name in [
        ("postgresql.cnpg.io/v1", "clusters", "../../secrets/x"),
        ("postgresql.cnpg.io/v1/../../api", "clusters", "noc-db"),
        ("postgresql.cnpg.io/v1", "clusters/x", "noc-db"),
    ]:
        with pytest.raises(KubeError):
            await client.custom(api_version, plural, name)
    assert api.requests == []


def test_a_quorum_of_standbys_says_how_many_a_commit_waits_for() -> None:
    """CloudNativePG's ``ANY 1 (a, b)`` shows both standbys as synchronous (quorum), yet one reply
    releases a commit. The lab's screen said "2 synchronous standby(s)", which read as more than
    the cluster promises (ADR #542)."""
    quorum = [{"sync_state": "quorum"}, {"sync_state": "quorum"}]
    role = {**ROLE, "replicas": quorum, "synchronous_standby_names": 'ANY 1 ("db-1", "db-3")'}
    assert availdb._synchronous(role, quorum) == "2 synchronous, a commit waits for 1 of them"
    assert availdb._synchronous({**role, "synchronous_standby_names": ""}, quorum) == (
        "2 synchronous"
    )
    assert availdb._synchronous(role, quorum[:1]) == "1 synchronous"

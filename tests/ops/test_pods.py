"""ADR #542: the appliance's pods on Kubernetes — the role label and the size, set in place."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import pytest

from kubefake import FakeApi, kube, pod
from netcorenoc.crosscutting.process import kube as k8s
from netcorenoc.crosscutting.process.kube import Kube, KubeError, Size
from netcorenoc.engine.operate import pods, takeover
from netcorenoc.store import Store


def test_quantities_are_read_the_way_kubernetes_writes_them() -> None:
    cpus = ("500m", "2", "1.5", "0.25", "2500m")
    assert [k8s.cpu_m(q) for q in cpus] == [500, 2000, 1500, 250, 2500]
    assert [k8s.memory_mib(q) for q in ("1Gi", "512Mi", "1G", "1073741824", "1048576k")] == [
        1024,
        512,
        954,
        1024,
        1000,
    ]
    for wrong in ("", None, "abc", "1x", "-1", "1e3", "2Gi"):
        assert k8s.cpu_m(wrong) is None
    for wrong in ("", None, "1m", "1Xi", "-5Mi"):
        assert k8s.memory_mib(wrong) is None
    assert Size.of({"cpu": "2", "memory": "2Gi"}) == Size(2000, 2048)
    assert Size.of({"cpu": "2"}) is None


def test_a_guaranteed_pod_keeps_its_class_and_a_burstable_one_keeps_its_requests() -> None:
    want = Size(2000, 2048)
    guaranteed = k8s.resize_patch(pod("p-0"), want)["spec"]["containers"][0]
    assert guaranteed["name"] == k8s.CONTAINER
    assert guaranteed["resources"]["requests"] == guaranteed["resources"]["limits"]
    assert guaranteed["resources"]["limits"] == {"cpu": "2000m", "memory": "2048Mi"}
    burstable = k8s.resize_patch(pod("p-0", qos="Burstable"), want)["spec"]["containers"][0]
    assert burstable["resources"]["requests"] == {"cpu": "250m", "memory": "256Mi"}
    small = k8s.resize_patch(pod("p-0", qos="Burstable"), Size(250, 256))["spec"]["containers"][0]
    assert small["resources"]["requests"] == {"cpu": "250m", "memory": "256Mi"}
    lower = k8s.resize_patch(pod("p-0", qos="Burstable"), Size(200, 128))["spec"]["containers"][0]
    assert lower["resources"]["requests"] == {"cpu": "200m", "memory": "128Mi"}, "never above"


def test_a_resize_the_kubelet_has_not_finished_is_shown_with_its_reason() -> None:
    p = pod("p-0")
    p["spec"]["containers"][0]["resources"]["limits"] = {"cpu": "4", "memory": "8Gi"}
    p["status"]["conditions"] = [
        {"type": "Ready", "status": "True"},
        {
            "type": "PodResizePending",
            "status": "True",
            "reason": "Infeasible",
            "message": "Node didn't have enough capacity: memory, requested: 8589934592",
        },
    ]
    shown = k8s.summary(p)
    assert shown["spec"] == {"cpu_m": 4000, "memory_mib": 8192}
    assert shown["applied"] == {"cpu_m": 1000, "memory_mib": 1024}
    assert shown["resize"]["state"] == "pending" and shown["resize"]["reason"] == "Infeasible"
    assert k8s.summary({})["spec"] is None and k8s.summary({})["resize"] is None


def test_the_cluster_is_found_only_inside_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sa = tmp_path / "sa"
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    assert Kube.from_environment(sa_dir=sa) is None, "no service account: Compose, systemd"
    kube(FakeApi(), sa)
    assert Kube.from_environment(sa_dir=sa) is None, "no API address"
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.96.0.1")
    monkeypatch.setenv("KUBERNETES_SERVICE_PORT", "6443")
    found = Kube.from_environment(sa_dir=sa)
    assert found is not None and found.base_url == "https://10.96.0.1:6443"
    assert found.namespace == "noc"
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "fd00:10:96::1")
    found = Kube.from_environment(sa_dir=sa)
    assert found is not None and found.base_url == "https://[fd00:10:96::1]:6443"


async def test_the_token_is_read_on_every_call_and_the_patch_is_a_strategic_merge(
    tmp_path: Path,
) -> None:
    api = FakeApi(pod("netcorenoc-0"))
    client = kube(api, tmp_path / "sa", token="first")
    current = await client.pod("netcorenoc-0")
    (tmp_path / "sa" / "token").write_text("rotated\n", encoding="utf-8")  # the kubelet rotated it
    after = await client.resize(current, Size(1500, 3072))
    assert [r.headers["authorization"] for r in api.requests] == ["Bearer first", "Bearer rotated"]
    patch = api.requests[1]
    assert patch.method == "PATCH" and patch.url.path.endswith("/pods/netcorenoc-0/resize")
    assert patch.headers["content-type"] == "application/strategic-merge-patch+json"
    assert k8s.summary(after)["spec"] == {"cpu_m": 1500, "memory_mib": 3072}


async def test_a_refusal_carries_the_api_s_message_and_a_bad_name_is_never_sent(
    tmp_path: Path,
) -> None:
    api = FakeApi(pod("netcorenoc-0"))
    api.forbidden.add("netcorenoc-0")
    client = kube(api, tmp_path / "sa")
    with pytest.raises(KubeError, match="is forbidden") as refused:
        await client.pod("netcorenoc-0")
    assert refused.value.status == 403
    with pytest.raises(KubeError, match="not found"):
        await client.pod("netcorenoc-9")
    for name in ("../secrets/x", "Upper", "a/resize", "x" * 254, ""):
        with pytest.raises(KubeError, match="not a pod name"):
            await client.pod(name)
    assert len(api.requests) == 2


async def _report(store: Store, name: str, role: str, age_s: float = 0.0) -> None:
    async with store.lock:
        await store.report_instance(name, role, time.time(), "0.30.0")
        await store.conn.execute(
            "UPDATE appliance_instance SET since = now() - make_interval(secs => ?), "
            "seen_at = now() - make_interval(secs => ?) "
            "WHERE name = ?",
            (age_s, age_s, name),
        )
        await store.commit()


async def _save(store: Store, cpu: int, memory: int) -> None:
    async with store.lock:
        await store.set_meta(pods.META_KEY, json.dumps({"cpu_m": cpu, "memory_mib": memory}))
        await store.commit()


def _patches(api: FakeApi) -> list[str]:
    return [
        r.url.path.removeprefix("/api/v1/namespaces/noc/pods/")
        for r in api.requests
        if r.method == "PATCH"
    ]


@pytest.fixture
def leading(store: Store, monkeypatch: pytest.MonkeyPatch) -> Store:
    """This process leads, as `netcorenoc-0` of its StatefulSet."""
    monkeypatch.setattr(takeover, "INSTANCE", "netcorenoc-0")
    monkeypatch.setattr(store, "led_since", time.time())
    monkeypatch.setattr(store, "instance_lost", False)
    return store


async def test_the_leader_labels_itself_and_the_other_pod_and_keeps_both_at_the_saved_size(
    leading: Store, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    api = FakeApi(pod("netcorenoc-0"), pod("netcorenoc-1"))
    keeper = pods.Pods(
        leading, kube(api, tmp_path / "sa", pods=("netcorenoc-0", "netcorenoc-1", "netcorenoc-2"))
    )
    caplog.set_level(logging.WARNING, logger="netcorenoc")
    await keeper.apply()
    assert _patches(api) == ["netcorenoc-0", "netcorenoc-1"], "labels only: nothing saved"
    assert [(p["name"], p["role"]) for p in keeper.pods] == [
        ("netcorenoc-0", "leader"),
        ("netcorenoc-1", "standby"),
    ], "netcorenoc-2 does not exist (scaled down): skipped, not an error"
    assert keeper.error is None and caplog.text.count("labelled") == 2
    api.requests.clear()
    await _save(leading, 2000, 2048)
    await keeper.apply()
    assert _patches(api) == ["netcorenoc-0/resize", "netcorenoc-1/resize"]
    assert all(p["spec"] == {"cpu_m": 2000, "memory_mib": 2048} for p in keeper.pods)
    assert caplog.text.count("resized to") == 2
    api.requests.clear()
    await keeper.apply()
    assert _patches(api) == [], "labelled and at the size: nothing to write"
    api.pods["netcorenoc-1"] = pod("netcorenoc-1")  # the StatefulSet created it again
    api.pods["netcorenoc-1"]["metadata"]["labels"] = {"netcorenoc-role": "leader"}  # say, restored
    await keeper.apply()
    assert _patches(api) == ["netcorenoc-1", "netcorenoc-1/resize"]


async def test_a_leader_cut_off_from_the_database_takes_no_label_from_anyone(
    leading: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It may already have been replaced: the label stays with whoever holds it."""
    api = FakeApi(pod("netcorenoc-0"), pod("netcorenoc-1"))
    api.pods["netcorenoc-1"]["metadata"]["labels"] = {"netcorenoc-role": "leader"}
    fresh = [False]
    keeper = pods.Pods(
        leading, kube(api, tmp_path / "sa", pods=("netcorenoc-1",)), lambda: fresh[0]
    )
    await _save(leading, 2000, 2048)
    await keeper.apply()
    assert api.requests == [], "not even a read: it does not lead as far as it can tell"
    monkeypatch.setattr(leading, "instance_lost", True)
    fresh[0] = True
    await keeper.apply()
    assert api.requests == []
    monkeypatch.setattr(leading, "instance_lost", False)
    await keeper.apply()
    assert _patches(api) == [
        "netcorenoc-0",
        "netcorenoc-0/resize",
        "netcorenoc-1",
        "netcorenoc-1/resize",
    ]


async def test_without_the_chart_s_list_the_standbys_seen_are_kept(
    leading: Store, tmp_path: Path
) -> None:
    api = FakeApi(pod("netcorenoc-0"), pod("netcorenoc-1"), pod("netcorenoc-2"))
    keeper = pods.Pods(leading, kube(api, tmp_path / "sa"))
    await _report(leading, "netcorenoc-1", "standby")
    await _report(leading, "netcorenoc-2", "standby", age_s=10 * pods.SEEN_S)  # gone
    await keeper.apply()
    assert [p["name"] for p in keeper.pods] == ["netcorenoc-0", "netcorenoc-1"]


async def test_a_refused_call_is_shown_and_logged_once(
    leading: Store, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    api = FakeApi(pod("netcorenoc-0"))
    api.forbidden.add("netcorenoc-0")
    keeper = pods.Pods(leading, kube(api, tmp_path / "sa"))
    caplog.set_level(logging.WARNING, logger="netcorenoc")
    for _ in range(3):
        await keeper.apply()
    assert keeper.error is not None and "forbidden" in keeper.error and "Role" in keeper.error
    assert keeper.pods == [{"name": "netcorenoc-0", "error": keeper.error}]
    assert caplog.text.count("pods:") == 1
    api.forbidden.clear()
    await keeper.apply()
    assert keeper.error is None


async def test_a_standby_takes_the_leader_label_off_its_own_pod(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A container restarted in place keeps its pod's labels: a former leader says it is not."""
    monkeypatch.setattr(takeover, "INSTANCE", "netcorenoc-1")
    monkeypatch.setattr(takeover, "POLL_S", 0.0)
    api = FakeApi(pod("netcorenoc-1"))
    api.pods["netcorenoc-1"]["metadata"]["labels"] = {"netcorenoc-role": "leader"}
    api.forbidden.add("netcorenoc-1")
    hook = takeover.Standby(store, None, kube(api, tmp_path / "sa"))
    await hook()
    assert not hook.labelled, "refused: tried again on the next call"
    api.forbidden.clear()
    await hook()
    await hook()
    assert hook.labelled and _patches(api) == ["netcorenoc-1", "netcorenoc-1"], "refused, then once"
    assert api.pods["netcorenoc-1"]["metadata"]["labels"]["netcorenoc-role"] == "standby"


async def test_nothing_runs_outside_a_cluster_and_an_unreadable_size_is_none(store: Store) -> None:
    keeper = pods.Pods(store, None)
    await keeper.loop()  # returns at once: the supervisor counts it done
    await keeper.apply()
    assert keeper.status(None)["available"] is False and keeper.pods == []
    for text in (None, "", "not json", "{}", '{"cpu_m": 100, "memory_mib": 512}', "[1, 2]"):
        assert pods.parse(text) is None
    assert pods.parse('{"cpu_m": 500, "memory_mib": 512}') == Size(500, 512)

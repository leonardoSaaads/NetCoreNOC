"""The site search as a Kubernetes Job (ADR #558): the leader's side against a fake API server, and
the Job's side running the real search against the database.

The leader creates one Job per run, named after it (so a new leader finds the old one's), fails the
run when Kubernetes says the Job failed or ended without writing a result, and deletes a stopped
run's Job only after it had ``GRACE_S`` to end by itself. The Job runs the same runner the appliance
runs on Compose, so the model, the trials and the judgement it leaves are the ones a child process
would have left; a ``SIGTERM`` ends the run as ``failed``, saying why.
"""

from __future__ import annotations

import asyncio
import copy
import json
import os
import signal
import time
from pathlib import Path
from typing import Any

import pytest
from test_site_search import _feed, _open_run

from kubefake import NAMESPACE, FakeApi, kube
from netcorenoc.crosscutting.process.kube import Kube
from netcorenoc.engine.model import gam, search_job
from netcorenoc.engine.model.search_job import (
    GONE,
    GRACE_S,
    INTERRUPTED,
    MARGIN_S,
    NO_RESULT,
    RUN_LABEL,
    JobRunner,
)
from netcorenoc.engine.model.site_search import Runner
from netcorenoc.engine.operate.engine import Engine
from netcorenoc.store import Store

JOBS = f"/apis/batch/v1/namespaces/{NAMESPACE}/jobs"
TEMPLATE: dict[str, Any] = {
    "apiVersion": "batch/v1",
    "kind": "Job",
    "metadata": {"name": "noc-search", "labels": {"app.kubernetes.io/component": "search"}},
    "spec": {
        "backoffLimit": 0,
        "template": {
            "metadata": {"labels": {"app.kubernetes.io/component": "search"}},
            "spec": {
                "restartPolicy": "Never",
                "serviceAccountName": "noc-search",
                "containers": [
                    {"name": "search", "command": ["python", "-m", "netcorenoc", "search", "run"]}
                ],
            },
        },
    },
}


def _runner(tmp_path: Path) -> tuple[JobRunner, FakeApi]:
    api = FakeApi()
    return JobRunner(kube(api, tmp_path / "sa"), copy.deepcopy(TEMPLATE)), api


async def _tick(runner: JobRunner, store: Store, now: float | None = None) -> None:
    """One maintenance tick, then the Kubernetes step it started (outside the lock)."""
    engine: Any = type("E", (), {"store": store})()
    async with store.lock:
        await runner.tick(engine, time.time() if now is None else now)
        await store.commit()
    await runner.settle()


async def _run(store: Store) -> dict[str, Any]:
    return (await store.search_runs(1))[0]


def _conclude(api: FakeApi, path: str, kind: str, reason: str = "", message: str = "") -> None:
    condition = {"type": kind, "status": "True", "reason": reason, "message": message}
    api.objects[path]["status"] = {"conditions": [condition]}


async def test_the_leader_starts_one_job_per_run_named_after_it(
    store: Store, tmp_path: Path
) -> None:
    runner, api = _runner(tmp_path)
    run_id = await _open_run(store, seconds=600.0)
    await _tick(runner, store)
    assert [path for path, _ in api.created] == [JOBS]
    job = api.created[0][1]
    assert job["metadata"]["name"] == f"noc-search-{run_id}"
    assert job["metadata"]["labels"][RUN_LABEL] == str(run_id)
    assert job["spec"]["template"]["metadata"]["labels"][RUN_LABEL] == str(run_id)
    assert job["spec"]["template"]["metadata"]["labels"]["app.kubernetes.io/component"] == "search"
    assert job["spec"]["activeDeadlineSeconds"] == int(600 + MARGIN_S)
    container = job["spec"]["template"]["spec"]["containers"][0]
    assert container["command"] == ["python", "-m", "netcorenoc", "search", "run"]
    assert container["args"] == [str(run_id)]
    assert runner.busy and runner.template == TEMPLATE, "the template itself is never changed"
    await _tick(runner, store)
    assert len(api.created) == 1, "a running Job is watched, not made again"
    assert (await _run(store))["status"] == "running"


async def test_a_new_leader_finds_the_job_the_old_one_made(store: Store, tmp_path: Path) -> None:
    old, api = _runner(tmp_path)
    run_id = await _open_run(store)
    await _tick(old, store)
    new = JobRunner(kube(api, tmp_path / "sa2"), copy.deepcopy(TEMPLATE))
    await _tick(new, store)
    assert len(api.created) == 1 and new.busy and new.name == f"noc-search-{run_id}"


async def test_a_failed_job_fails_its_run_with_kubernetes_reason(
    store: Store, tmp_path: Path
) -> None:
    runner, api = _runner(tmp_path)
    run_id = await _open_run(store)
    await _tick(runner, store)
    _conclude(
        api,
        f"{JOBS}/noc-search-{run_id}",
        "Failed",
        "DeadlineExceeded",
        "Job was active longer than specified deadline",
    )
    await _tick(runner, store)
    await _tick(runner, store)  # the next tick writes what the step found
    run = await _run(store)
    assert run["status"] == "failed" and "DeadlineExceeded" in run["note"], run
    assert "longer than specified deadline" in run["note"]
    assert not runner.busy


async def test_a_job_that_ends_without_a_result_fails_its_run(store: Store, tmp_path: Path) -> None:
    runner, api = _runner(tmp_path)
    run_id = await _open_run(store)
    await _tick(runner, store)
    _conclude(api, f"{JOBS}/noc-search-{run_id}", "Complete")
    await _tick(runner, store)
    await _tick(runner, store)  # the next tick writes what the step found
    run = await _run(store)
    assert (run["status"], run["note"]) == ("failed", NO_RESULT)


async def test_a_job_that_recorded_its_result_is_left_alone(store: Store, tmp_path: Path) -> None:
    runner, api = _runner(tmp_path)
    run_id = await _open_run(store)
    await _tick(runner, store)
    async with store.lock:  # what the Job writes as it ends
        await store.finish_search_run(run_id, "done", time.time(), "the Job's verdict")
        await store.commit()
    _conclude(api, f"{JOBS}/noc-search-{run_id}", "Complete")
    await _tick(runner, store)
    run = await _run(store)
    assert (run["status"], run["note"]) == ("done", "the Job's verdict")
    assert not runner.busy and not api.deleted


async def test_a_job_deleted_by_hand_fails_its_run(store: Store, tmp_path: Path) -> None:
    runner, api = _runner(tmp_path)
    run_id = await _open_run(store)
    await _tick(runner, store)
    del api.objects[f"{JOBS}/noc-search-{run_id}"]
    await _tick(runner, store)
    await _tick(runner, store)  # the next tick writes what the step found
    run = await _run(store)
    assert (run["status"], run["note"]) == ("failed", GONE)
    assert len(api.created) == 1, "a vanished Job is not made again for the same run"


async def test_a_stopped_run_s_job_is_deleted_only_after_the_grace(
    store: Store, tmp_path: Path
) -> None:
    runner, api = _runner(tmp_path)
    run_id = await _open_run(store)
    path = f"{JOBS}/noc-search-{run_id}"
    await _tick(runner, store)
    api.objects[path]["status"] = {"active": 1}
    async with store.lock:
        await store.finish_search_run(run_id, "stopped", time.time(), "stopped by admin")
        await store.commit()
    t = time.time()
    await _tick(runner, store, t)
    await _tick(runner, store, t + GRACE_S - 1)
    assert not api.deleted, "the Job reads the stop itself; it is given the time to"
    await _tick(runner, store, t + GRACE_S)
    assert api.deleted == [(path, {**api.deleted[0][1], "propagationPolicy": "Background"})]
    assert not runner.busy
    assert (await _run(store))["status"] == "stopped", "the admin's stop stays the run's end"


async def test_a_stopped_run_s_finished_job_is_not_deleted(store: Store, tmp_path: Path) -> None:
    runner, api = _runner(tmp_path)
    run_id = await _open_run(store)
    await _tick(runner, store)
    async with store.lock:
        await store.finish_search_run(run_id, "stopped", time.time(), "stopped by admin")
        await store.commit()
    _conclude(api, f"{JOBS}/noc-search-{run_id}", "Complete")
    await _tick(runner, store)
    await _tick(runner, store, time.time() + GRACE_S)
    assert not api.deleted and not runner.busy, "its TTL removes it"


@pytest.mark.parametrize(
    ("change", "said"),
    [
        (lambda t: t.update(kind="Pod"), "not a batch/v1 Job"),
        (lambda t: t["metadata"].update(name="x" * 51), "at most 50 characters"),
        (lambda t: t["metadata"].update(name="Not_A_Name"), "at most 50 characters"),
        (lambda t: t["spec"]["template"]["spec"].update(containers=[]), "names no container"),
    ],
)
def test_a_template_the_leader_cannot_use_is_refused(
    tmp_path: Path, change: Any, said: str
) -> None:
    template = copy.deepcopy(TEMPLATE)
    change(template)
    with pytest.raises(ValueError, match=said):
        JobRunner(kube(FakeApi(), tmp_path / "sa"), template)


def test_the_leader_runs_the_job_only_when_the_chart_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("NETCORENOC_SEARCH_JOB", raising=False)
    assert isinstance(search_job.runner_for(), Runner), "Compose: the child process, as before"
    template = tmp_path / "job.json"
    template.write_text(json.dumps(TEMPLATE), encoding="utf-8")
    monkeypatch.setenv("NETCORENOC_SEARCH_JOB", str(template))
    monkeypatch.setattr(Kube, "from_environment", classmethod(lambda cls: None))
    assert isinstance(search_job.runner_for(), Runner), "outside a cluster there is no Job"
    client = kube(FakeApi(), tmp_path / "sa")
    monkeypatch.setattr(Kube, "from_environment", classmethod(lambda cls: client))
    assert isinstance(search_job.runner_for(), JobRunner)
    template.write_text("{not json", encoding="utf-8")
    assert isinstance(search_job.runner_for(), Runner), "a broken template: the search still runs"


async def test_each_run_s_job_follows_the_template_as_it_is_now(
    store: Store, tmp_path: Path
) -> None:
    path = tmp_path / "job.json"
    path.write_text(json.dumps(TEMPLATE), encoding="utf-8")
    api = FakeApi()
    runner = JobRunner.from_file(kube(api, tmp_path / "sa"), path)
    changed = copy.deepcopy(TEMPLATE)
    changed["spec"]["template"]["spec"]["containers"][0]["resources"] = {"limits": {"cpu": "2"}}
    path.write_text(json.dumps(changed), encoding="utf-8")  # a `helm upgrade`, no restart
    await _open_run(store)
    await _tick(runner, store)
    container = api.created[0][1]["spec"]["template"]["spec"]["containers"][0]
    assert container["resources"] == {"limits": {"cpu": "2"}}
    path.write_text("{broken", encoding="utf-8")
    async with store.lock:
        await store.finish_search_run(1, "done", time.time(), "")
        await store.commit()
    await _open_run(store)
    await _tick(runner, store)
    assert len(api.created) == 2, "a broken template on disk: the last good one is used"


# -- the Job's side ----------------------------------------------------------------------------


async def test_the_job_runs_the_search_to_its_end(
    store: Store, test_model: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    await Engine(store, asyncio.Queue()).start()
    _feed(monkeypatch, store, 30)
    run_id = await _open_run(store)
    assert await asyncio.wait_for(search_job.run_in_job(store, run_id, poll_s=0.2), 120) == 0
    run = await _run(store)
    assert run["status"] == "done" and run["model_version_id"], run
    assert await store.search_trials(run_id), "the Job wrote its trials"
    versions = [v for v in await store.list_model_versions(5) if v["kind"] == gam.KIND]
    assert [v["id"] for v in versions] == [run["model_version_id"]]
    assert await store.active_model_version() is None, "the Job never activates its model"


async def test_the_ingest_lock_is_never_held_while_kubernetes_answers(
    store: Store, tmp_path: Path
) -> None:
    """The lab's loaded API server stalled classification for 30 s while the leader waited on it
    under `store.lock`: a slow answer now holds no lock — the tick returns at once."""
    api = FakeApi()
    answered = asyncio.Event()
    real = api.send

    async def slow(request: Any) -> tuple[int, bytes]:
        await answered.wait()
        return await real(request)

    kube(api, tmp_path / "sa")  # the service-account directory
    client = Kube("https://kube.test", NAMESPACE, tmp_path / "sa", send=slow)
    runner = JobRunner(client, copy.deepcopy(TEMPLATE))
    await _open_run(store)
    engine: Any = type("E", (), {"store": store})()
    async with store.lock:
        await asyncio.wait_for(runner.tick(engine, time.time()), 1.0)
        await store.commit()
    assert not api.created, "the tick returned while the API server was still answering"
    answered.set()
    await runner.settle()
    assert len(api.created) == 1


async def test_a_job_whose_run_already_ended_does_nothing(store: Store) -> None:
    run_id = await _open_run(store)
    async with store.lock:
        await store.finish_search_run(run_id, "stopped", time.time(), "stopped by admin")
        await store.commit()
    assert await search_job.run_in_job(store, run_id, poll_s=0.05) == 0
    assert await search_job.run_in_job(store, run_id + 1, poll_s=0.05) == 0
    assert (await _run(store))["note"] == "stopped by admin"


async def test_a_sigterm_ends_the_run_as_failed_saying_why(
    store: Store, test_model: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    await Engine(store, asyncio.Queue()).start()
    _feed(monkeypatch, store, 600)
    run_id = await _open_run(store, trials=6, max_rounds=400, min_rounds=40, seconds=120.0)
    task = asyncio.create_task(search_job.run_in_job(store, run_id, poll_s=0.1))
    deadline = time.monotonic() + 60
    while not await store.search_trials(run_id) and time.monotonic() < deadline:
        await asyncio.sleep(0.1)
    assert not task.done(), "the search ended before the signal could reach it"
    os.kill(os.getpid(), signal.SIGTERM)  # the Job's handler takes it, not pytest's process
    assert await asyncio.wait_for(task, 60) == 0
    run = await _run(store)
    assert (run["status"], run["note"]) == ("failed", INTERRUPTED), (
        f"an interrupted run must not read as an admin's stop: {run}"
    )
    assert run["model_version_id"] is None, "a model fitted while the pod was stopping is not kept"

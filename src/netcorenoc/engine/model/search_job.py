"""The site search as a Kubernetes Job: its own pod, its own CPU, never the receiver's (ADR #558).

On Compose the search's worker is a child process of the appliance (`site_search.py`, ADR #413),
so a fit and the trap receiver share the container's CPU. On Kubernetes the leader starts the
search as a ``batch/v1`` Job instead, from the template the chart renders
(``NETCORENOC_SEARCH_JOB``, a JSON file from a ConfigMap), and the Job's pod runs the same
`site_search.Runner` to the run's end: reads the labelled rows, fits, writes each trial, judges,
registers the ``model_version`` and finishes the run. The model is never activated; that stays an
admin's act, as it was.

Two sides, one module:

* **The leader** (:class:`JobRunner`, on the maintenance tick, as `site_search.Runner` was; its
  calls to the API server in a task of their own, never under the ingest lock): a run
  is ``running`` and its Job does not exist, so it creates it (named after the run, so a new leader
  finds the one the old leader made); the Job failed, or ended and left the run ``running``, so it
  finishes the run as ``failed`` with Kubernetes' reason; the run was stopped and the Job is still
  active ``GRACE_S`` later, so it deletes the Job. The deadline is the budget's time plus
  ``MARGIN_S``.
* **The Job** (:func:`run_in_job`, ``python -m netcorenoc search run <id>``): ticks the runner every
  ``POLL_S``, reading an admin's stop from the database; a ``SIGTERM`` (a drain, a deleted Job)
  stops the worker and finishes the run as ``failed``, saying so.

The chart's Role lets the appliance create, read and delete Jobs; its ValidatingAdmissionPolicy
refuses any Job the appliance's account sends that is not this one (the release's image, this
command, the search's own token-less account, no other Secret).
"""

from __future__ import annotations

import asyncio
import copy
import json
import logging
import re
import signal
import time
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from netcorenoc.crosscutting.process.kube import Kube, KubeError
from netcorenoc.crosscutting.process.settings import read_env
from netcorenoc.engine.model import site_search

if TYPE_CHECKING:  # pragma: no cover - type-only
    from netcorenoc.crosscutting.process.settings import Settings
    from netcorenoc.engine.operate.engine import Engine

__all__ = ["RUN_LABEL", "AnyRunner", "JobRunner", "main", "run_in_job", "runner_for"]

log = logging.getLogger("netcorenoc")

JOBS = ("batch/v1", "jobs")
#: The label each search Job and its pod carry: the run they fit.
RUN_LABEL = "netcorenoc.io/search-run"
#: Beyond the budget's own time: reading the rows, the final fit, the judge, a slow image pull.
MARGIN_S = 900.0
#: How long the leader lets a stopped run's Job end by itself before it deletes it.
GRACE_S = 60.0
#: How often the Job reads the run back (an admin's stop) and moves trials into the database.
POLL_S = 2.0
#: How long the Job keeps trying a database it cannot reach before it gives the run up.
GIVE_UP_S = 300.0
INTERRUPTED = "Kubernetes stopped the search's pod before it finished (a drain or a deleted Job)"
GONE = "the search's Job was deleted before it finished"
NO_RESULT = "the search's Job ended without recording a result"
_JOB_NAME = re.compile(r"^[a-z0-9]([-a-z0-9]{0,48}[a-z0-9])?$")  # leaves room for -<run id>


class JobRunner:
    """The leader's side: one Job per run, created, watched and, after a stop, deleted."""

    def __init__(self, kube: Kube, template: dict[str, Any], path: Path | None = None) -> None:
        _check(template)
        self.kube, self.template, self.path = kube, template, path
        self.name: str | None = None  # the Job of the run in flight, as this leader knows it
        self.since = 0.0  # when this leader saw that run end with its Job still active
        self.task: asyncio.Task[None] | None = None  # the Kubernetes step in flight
        self.found: tuple[int, str] | None = None  # a run its Job left unfinished, and why

    @classmethod
    def from_file(cls, kube: Kube, path: Path) -> JobRunner:
        return cls(kube, _load(path), path)

    def _fresh(self) -> None:
        """Read the template again before a run's Job is made: a ``helm upgrade`` that changes it
        (its size, say) without restarting this pod still applies to the next search."""
        if self.path is None:
            return
        try:
            self.template = _load(self.path)
        except ValueError as exc:
            log.error("%s; the last good one is used", exc)

    @property
    def busy(self) -> bool:
        return self.name is not None

    def job_name(self, run_id: int) -> str:
        return f"{self.template['metadata']['name']}-{run_id}"

    def document(self, run: dict[str, Any]) -> dict[str, Any]:
        """The template, made this run's: its name, its label, its deadline and its argument."""
        run_id = int(run["id"])
        budget = {**asdict(site_search.DEFAULT_BUDGET), **(run.get("budget") or {})}
        doc = copy.deepcopy(self.template)
        doc["metadata"]["name"] = self.job_name(run_id)
        doc["metadata"].setdefault("labels", {})[RUN_LABEL] = str(run_id)
        pod = doc["spec"]["template"]
        pod.setdefault("metadata", {}).setdefault("labels", {})[RUN_LABEL] = str(run_id)
        doc["spec"]["activeDeadlineSeconds"] = int(float(budget["seconds"]) + MARGIN_S)
        pod["spec"]["containers"][0]["args"] = [str(run_id)]
        return doc

    async def tick(self, engine: Engine, now: float) -> None:
        """One step. The caller holds ``store.lock`` and commits, so this only reads and writes the
        database: what Kubernetes says is read by :meth:`_step`, a task of its own that holds no
        lock, and written here at the next tick. The ingest path waits on ``store.lock``, and an
        API server that answers in seconds must not hold it: the lab's loaded server stalled
        classification for 30 s when this call was made under the lock."""
        store = engine.store
        runs = await store.search_runs(limit=1)
        run = runs[0] if runs else None
        found, self.found = self.found, None
        if (
            found is not None
            and run is not None
            and run["status"] == "running"
            and int(run["id"]) == found[0]
        ):  # the Job writes the run's end before it exits: a run still `running` was left so
            await store.finish_search_run(found[0], "failed", now, found[1])
            log.warning("site search %d: %s", *found)
            run = {**run, "status": "failed"}
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(self._step(run, now))

    async def settle(self) -> None:
        """Wait for the Kubernetes step in flight (what the next tick would otherwise find)."""
        if self.task is not None:
            await self.task

    async def _step(self, run: dict[str, Any] | None, now: float) -> None:
        try:
            if run is None or run["status"] != "running":
                await self._linger(now)
            else:
                await self._watch(run)
        except KubeError as exc:  # the next tick tries again
            log.warning("site search: the Kubernetes API refused or was unreachable: %s", exc)
        except Exception:
            log.exception("site search: the Kubernetes step failed; the next tick tries again")

    async def _watch(self, run: dict[str, Any]) -> None:
        run_id = int(run["id"])
        name = self.job_name(run_id)
        job = await self._get(name)
        if job is None:
            if self.name == name:  # it was there, and is gone while its run still runs
                self.found, self.name = (run_id, GONE), None
                return
            self._fresh()
            try:
                await self.kube.create(*JOBS, self.document(run))
            except KubeError as exc:
                if exc.status != 409:  # 409: it exists already, made a moment ago
                    raise
            log.info("site search %d: started its Job %s", run_id, name)
            self.name, self.since = name, 0.0
            return
        self.name, self.since = name, 0.0
        ended = _ended(job)
        if ended is not None:
            self.found, self.name = (run_id, ended), None

    async def _linger(self, now: float) -> None:
        """The run ended (an admin stopped it) and this leader knows its Job: the Job reads the
        stop itself and exits within seconds; still active ``GRACE_S`` later, it is deleted."""
        if self.name is None:
            return
        job = await self._get(self.name)
        if job is None or _ended(job) is not None or not (job.get("status") or {}).get("active"):
            self.name = None
            return
        if not self.since:
            self.since = now
        elif now - self.since >= GRACE_S:
            await self.kube.delete(*JOBS, self.name)
            log.warning("site search: deleted Job %s, still running after its stop", self.name)
            self.name = None

    async def _get(self, name: str) -> dict[str, Any] | None:
        try:
            return await self.kube.custom(*JOBS, name)
        except KubeError as exc:
            if exc.status == 404:
                return None
            raise


AnyRunner = site_search.Runner | JobRunner


def _load(path: Path) -> dict[str, Any]:
    try:
        template = json.loads(path.read_text(encoding="utf-8"))
        _check(template)
    except (OSError, ValueError) as exc:
        raise ValueError(f"the search's Job template at {path} is unusable: {exc}") from exc
    return dict(template)


def _check(template: Any) -> None:
    """A Job the leader can make runs of, or a ``ValueError`` that says what is wrong with it."""
    if not isinstance(template, dict):
        raise ValueError("not a JSON object")
    if (template.get("apiVersion"), template.get("kind")) != ("batch/v1", "Job"):
        raise ValueError("not a batch/v1 Job")
    name = (template.get("metadata") or {}).get("name")
    if not isinstance(name, str) or not _JOB_NAME.match(name):
        raise ValueError(f"metadata.name {name!r} is not a name of at most 50 characters")
    containers = (((template.get("spec") or {}).get("template") or {}).get("spec") or {}).get(
        "containers"
    )
    if not isinstance(containers, list) or not containers or not isinstance(containers[0], dict):
        raise ValueError("spec.template.spec.containers names no container")


def _ended(job: dict[str, Any]) -> str | None:
    """Why the Job is over, in a sentence, or ``None`` while it is not."""
    for condition in (job.get("status") or {}).get("conditions") or []:
        if condition.get("status") != "True":
            continue
        if condition.get("type") == "Failed":
            reason = condition.get("reason") or "Failed"
            return f"the search's Job failed ({reason}): {condition.get('message') or ''}".strip()
        if condition.get("type") == "Complete":
            return NO_RESULT
    return None


def runner_for() -> AnyRunner:
    """The leader's runner: a Job on Kubernetes when the chart gave a template, else the child
    process. A template that cannot be used is logged, and the search runs as it always did."""
    path = (read_env("SEARCH_JOB", "") or "").strip()
    if not path:
        return site_search.Runner()
    kube = Kube.from_environment()
    if kube is None:
        log.warning("NETCORENOC_SEARCH_JOB is set outside Kubernetes; the search runs in-process")
        return site_search.Runner()
    try:
        return JobRunner.from_file(kube, Path(path))
    except ValueError as exc:
        log.error("%s; the search runs in this process instead", exc)
        return site_search.Runner()


async def run_in_job(store: Any, run_id: int, *, poll_s: float = POLL_S) -> int:
    """The Job's side: run ``run_id`` to its end with `site_search.Runner`; 0 once the run has an
    end in the database (this Job's or an earlier one's), 1 if the database stayed out of reach."""
    runner = site_search.Runner()
    engine: Any = SimpleNamespace(store=store)
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, runner.interrupt, INTERRUPTED)
    failing_since = 0.0
    try:
        while True:
            now = time.time()
            try:
                async with store.lock:
                    if not runner.busy:
                        runs = await store.search_runs(limit=1)
                        run = runs[0] if runs else None
                        if run is None or int(run["id"]) != run_id or run["status"] != "running":
                            log.info("site search %d: ended; this Job is done", run_id)
                            return 0
                        if runner.interrupted:
                            await store.finish_search_run(run_id, "failed", now, INTERRUPTED)
                            await store.commit()
                            return 0
                    await runner.tick(engine, now)
                    await store.commit()
                failing_since = 0.0
            except Exception:
                await _quiet(store.rollback())
                log.exception("site search %d: a step failed; trying again", run_id)
                failing_since = failing_since or now
                if now - failing_since >= GIVE_UP_S:
                    return 1
            await asyncio.sleep(poll_s)
    finally:
        runner.close()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.remove_signal_handler(sig)


async def _quiet(step: Any) -> None:
    try:
        await step
    except Exception:  # the connection that failed the step may fail the rollback too
        log.debug("rollback failed", exc_info=True)


def main(settings: Settings, run_id: int) -> int:
    """``python -m netcorenoc search run <id>``: the command the chart's Job template runs."""
    from netcorenoc.crosscutting.process.logsetup import configure_logging
    from netcorenoc.store.cli.database import _open

    configure_logging(settings.log_json)

    async def go() -> int:
        store = await _open(settings)
        try:
            return await run_in_job(store, run_id)
        finally:
            await store.close()

    return asyncio.run(go())

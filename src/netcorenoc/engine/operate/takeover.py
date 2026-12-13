"""Two appliances on one schema: the standby's wait, the leader's watch (ADR #542).

Kubernetes runs the appliance as a StatefulSet of two pods; the schema's instance lock
(`store/lifecycle.py`) decides which one leads. This module is everything either does about it:

* **The standby** (:class:`Standby`) is the hook the store awaits between two tries for the lock.
  It reports itself in ``appliance_instance`` and **hands its spool over**: a pod that led before —
  killed, partitioned, rescheduled with its volume — may hold traps it received and never
  classified. They are copied into ``spool_handoff`` in the transaction that moves this spool's own
  cursor past them, so they are handed over exactly once, and replayed here never again.
* **The leader** drains ``spool_handoff`` into its own spool (:func:`drain`), where the engine
  classifies those traps like any other; ends, once, what the previous leader left running
  (:func:`take_over`); and **watches its own lead** (:class:`Leader`): a heartbeat row every few
  seconds, and a step-down — the process exits, its orchestrator restarts it as a standby — when it
  has lost the lock to another appliance, or has not reached the database for ``watchdog_s``. A
  partitioned pod must not keep receiving traps nobody will classify, nor keep acting on cases.

A trap handed over arrives late, out of order with what the leader received meanwhile; the alarm
store keeps a late raise from reopening an alarm a later clear closed (`store/alarms.py`).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import socket
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

from netcorenoc import __version__
from netcorenoc.crosscutting import standby_http
from netcorenoc.crosscutting.kube import Kube, KubeError, summary
from netcorenoc.engine.noc import agent_loop
from netcorenoc.engine.operate import spoolid
from netcorenoc.ingest.process import IngestProcess
from netcorenoc.ingest.spool import SpoolReader
from netcorenoc.store import (
    OPEN_ERRORS,
    STORAGE_ERRORS,
    MissingSchemaError,
    PendingMigrationsError,
    Store,
    StoreRefusedError,
)

if TYPE_CHECKING:  # pragma: no cover - type-only, no runtime edge (tests/repo/test_layers.py)
    from netcorenoc.crosscutting.settings import Settings
    from netcorenoc.engine.operate.engine import Engine

__all__ = [
    "INSTANCE",
    "Leader",
    "Standby",
    "StepDownError",
    "close_receiver",
    "drain",
    "hand_over",
    "lead",
    "linger",
    "open_store",
    "release_probes",
    "take_over",
    "waiting",
]

log = logging.getLogger("netcorenoc")

#: This process's name: the pod's, under Kubernetes (a StatefulSet's are stable).
INSTANCE = (socket.gethostname() or "netcorenoc")[:253]
#: The standby: between two tries for the lock, and between two reports (and hand-overs).
POLL_S = 2.0
#: A standby that cannot open the store yet — the database or the schema not there — tries again.
OPEN_RETRY_S = 5.0
#: How long a new leader waits for its labels before going on (the leader's loop retries).
LABEL_WAIT_S = 3.0
#: A leader that stopped goes on receiving until its successor holds the traps' Service: at most
#: this long, then this long after its label moved, while kube-proxy and the load balancer follow.
LINGER_MAX_S = 20.0
LINGER_AFTER_S = 2.0
#: How long a new leader's ``/healthz`` stays alive while its engine warms up and replays its spool
#: (the chart's five minutes to start): past it, a start that hangs fails liveness and is restarted.
WARMUP_S = 300.0
_probes: list[standby_http.ProbeServer] = []
_leading: list[Standby] = []  # the lock taken, the receiver not bound yet: `lead`
_receivers: list[tuple[IngestProcess, Kube]] = []  # the lock still held: `close_receiver`
#: What a standby waits out rather than exits on: what a first install, or the migration Job of an
#: upgrade, puts right by itself.
NOT_YET: tuple[type[BaseException], ...] = (MissingSchemaError, PendingMigrationsError)
NOT_YET += OPEN_ERRORS
REPORT_EVERY_S = 10.0
#: The leader: its heartbeat, and how long an instance may go unseen before its row is removed.
HEARTBEAT_S = 5.0
FORGET_AFTER_S = 3600.0
#: Records per transaction, both ways; and a hand-over's most per try, so the lock is tried often.
BATCH = 500
HAND_OVER_MAX = 20_000
DRAIN_EVERY_S = 2.0


class StepDownError(RuntimeError):
    """This process stops leading. A sentence for the log, then a non-zero exit (`main.py`)."""


async def hand_over(store: Store, directory: Path, limit: int = HAND_OVER_MAX) -> int:
    """Copy what this spool holds past its cursor into ``spool_handoff``; how many records.

    Each batch and the cursor that passes it are one transaction: a standby stopped half-way hands
    over the rest next time, and never a record twice (``ON CONFLICT DO NOTHING`` covers the one
    case left, a commit whose answer was lost). Takes ``store.lock`` per batch itself."""
    spool, cursor = await spoolid.resume(store, directory)
    reader = SpoolReader(directory, cursor)
    total = 0
    try:
        while total < limit and (records := reader.read(min(BATCH, limit - total))):
            records = records[: limit - total]  # the reader may give more: they wait for next time
            async with store.lock:
                await store.hand_over(spool, records, INSTANCE)
                await store.set_meta(spoolid.cursor_key(spool), str(records[-1][0]))
                await store.commit()
            total += len(records)
    finally:
        reader.close()
    if total:
        log.warning("handed %d spooled trap(s) over to the leader (spool %s)", total, spool)
    return total


class Standby:
    """What `lifecycle._take_instance` awaits between two tries for the instance lock."""

    def __init__(self, store: Store, spool: Path | None, kube: Kube | None = None) -> None:
        self.store, self.spool, self.kube = store, spool, kube
        self.labelled = kube is None  # on Kubernetes, until this pod says it is a standby
        self.since = time.time()
        self.handed = 0
        self._next = 0.0
        self._said: str | None = None

    async def __call__(self) -> None:
        await asyncio.sleep(POLL_S)
        if not self.labelled:
            await self._label()
        if time.monotonic() < self._next:
            return
        self._next = time.monotonic() + REPORT_EVERY_S
        try:
            async with self.store.lock:
                await self.store.report_instance(INSTANCE, "standby", self.since, __version__)
                await self.store.commit()
            if self.spool is not None and self.spool.is_dir():
                self.handed += await hand_over(self.store, self.spool)
        except STORAGE_ERRORS:
            raise  # the connection: `_take_instance` replaces it and waits on
        except OPEN_ERRORS as exc:  # a schema not migrated yet, a privilege not granted
            async with self.store.lock:
                with contextlib.suppress(*STORAGE_ERRORS):
                    await self.store.rollback()
            if self._said != str(exc):
                self._said = str(exc)
                log.warning("standby: could not report itself or hand its spool over: %s", exc)

    async def lead(self) -> None:
        """Label this pod the leader, and every other pod a standby, the moment its receiver is
        bound (ADR #542). The traps' Service then sends here before the engine has warmed up, where
        waiting for the leader's loop cost the lab ~9 s of lost traps; and the leader that stopped,
        which goes on receiving until its label moves (`linger`), stops. The loop labels them
        again if this fails."""
        if self.kube is None:
            return
        try:
            async with asyncio.timeout(LABEL_WAIT_S):
                await self.kube.label(INSTANCE, "leader")
                for name in sorted(set(self.kube.pods) - {INSTANCE}):
                    with contextlib.suppress(KubeError):  # scaled down, or not ours to label
                        await self.kube.label(name, "standby")
        except (KubeError, TimeoutError) as exc:
            log.warning("could not label this pod the leader yet: %s", exc or "no answer")

    async def _label(self) -> None:
        """Take the leader's label off this pod: a container restarted in place keeps its labels,
        and a Service would go on sending a former leader's traffic here (ADR #542)."""
        assert self.kube is not None
        try:
            await self.kube.label(INSTANCE, "standby")
            self.labelled = True
        except KubeError as exc:
            if self._said != str(exc):
                self._said = str(exc)
                log.warning("standby: could not label its pod: %s", exc)


@contextlib.asynccontextmanager
async def waiting(store: Store, settings: Settings) -> AsyncIterator[None]:
    """While the block opens the store: with ``NETCORENOC_STANDBY=1``, wait for the lock as a
    standby, answering the orchestrator's probes on the console's port (`standby_http`)."""
    if not settings.standby:
        yield
        return
    tls = settings.tls_enabled
    context = standby_http.tls_context(settings.tls_cert, settings.tls_key) if tls else None
    warming: list[float] = []  # once the lock is held: until when /healthz still answers
    server = await standby_http.serve(
        settings.http_host,
        settings.http_port,
        context,
        alive=lambda: not warming or time.monotonic() < warming[0],
    )
    spool = settings.spool_path if settings.ingest_processes else None
    standby = store.standby = Standby(store, spool, Kube.from_environment(settings.kube_pods))
    try:
        yield
    except BaseException:
        await server.close()
        raise
    finally:
        store.standby = None
    warming.append(time.monotonic() + WARMUP_S)
    _probes.append(server)  # answered until the console's server takes the port: `release_probes`
    _leading.append(standby)  # labelled once its receiver is bound: `lead`
    log.warning("instance lock taken: %s leads schema %s", INSTANCE, settings.db_schema)


async def lead() -> None:
    """The receiver is bound: the traps' Service may send here now (`Standby.lead`)."""
    while _leading:
        await _leading.pop().lead()


async def close_receiver(transport: Any, settings: Settings) -> None:
    """Stop receiving traps: at once, or — a leader on Kubernetes, with a standby to follow it —
    once the lock is released and the traps' Service has moved (`linger`). The chart publishes
    the leader's address while it terminates, so what arrives meanwhile is spooled, not lost, and
    handed over when this pod next starts; the lab lost ~3 s of traps without it."""
    kube = Kube.from_environment(settings.kube_pods) if settings.standby else None
    if kube is not None and isinstance(transport, IngestProcess):
        _receivers.append((transport, kube))
        return
    transport.close()
    if isinstance(transport, IngestProcess):
        await transport.wait_closed()  # what it already received is written to the spool


async def linger() -> None:
    """After the lock is released: receive until this pod is no longer labelled the leader — its
    successor relabels it once its own receiver is bound — then `LINGER_AFTER_S` more."""
    while _receivers:
        transport, kube = _receivers.pop()
        deadline = time.monotonic() + LINGER_MAX_S
        while time.monotonic() < deadline:
            with contextlib.suppress(KubeError, TimeoutError):
                pod = await asyncio.wait_for(kube.pod(INSTANCE), LABEL_WAIT_S)
                if summary(pod)["role"] != "leader":
                    await asyncio.sleep(LINGER_AFTER_S)
                    break
            await asyncio.sleep(0.5)
        transport.close()
        await transport.wait_closed()
        log.info("receiver closed: the traps' Service has moved on (ADR #542)")


async def release_probes() -> list[socket.socket] | None:
    """Stop the standby's probe server and give its listening sockets to the console's own server,
    which accepts on them: a request that arrives between the two waits instead of being refused.
    ``None`` when there was none — the console binds its port itself."""
    return await _probes.pop().close(keep=True) if _probes else None


async def open_store(store: Store, settings: Settings) -> None:
    """``store.open()``; with ``NETCORENOC_STANDBY=1``, **waited for** (ADR #542).

    On a first install the pods start beside a database that is not up yet, and before the
    migration Job has created the schema. A pod that exited would never be Ready, and an
    orchestrator that waits for it (``helm --wait``, Argo CD's sync) would never run the Job: so a
    standby waits, answering its probes, and says why once per distinct reason. A refusal no wait
    puts right — a server too old — still stops it.
    """
    said = ""
    while True:
        try:
            await store.open()
            return
        except StoreRefusedError as exc:
            if not settings.standby or not isinstance(exc, NOT_YET):
                raise
            reason = str(exc)
        except OPEN_ERRORS as exc:
            if not settings.standby:
                raise
            reason = f"{type(exc).__name__}: {exc}"
        await store.close()
        if reason != said:
            said = reason
            log.warning(
                "standby: the store cannot be opened yet (%s); trying every %.0f s",
                reason,
                OPEN_RETRY_S,
            )
        await asyncio.sleep(OPEN_RETRY_S)


async def take_over(store: Store) -> None:
    """Takeover hygiene, before the loops start: end what the previous leader left running."""
    async with store.lock:
        now = time.time()
        runs, searches = await store.end_interrupted(now)
        resumed = await agent_loop.resume_interrupted(store, runs, now)  # ADR #543
        await store.commit()
    if runs or searches:
        log.warning(
            "takeover: ended %d agent run(s) (%d resumed) and %d search(es) left running",
            len(runs),
            resumed,
            searches,
        )


async def drain(store: Store, engine: Engine) -> None:
    """The leader's loop: records a standby handed over, into this spool, then forgotten.

    Forgotten only once the spool took them, so a leader that stops between the two replays them
    after a restart — at least once, as a proxy's batches are (ADR #512)."""
    refused = False
    while True:
        await asyncio.sleep(DRAIN_EVERY_S)
        append = engine.handoff_spool
        if append is None:  # the in-process receiver has no spool to put them in
            continue
        async with store.reading():
            rows = await store.handed_over(BATCH)
        if not rows:
            continue
        if not await append([payload for _, _, payload in rows]):
            if not refused:  # said once: a full spool is already the operator's warning
                log.warning("the spool refused %d handed-over trap(s): tried again", len(rows))
            refused = True
            continue
        refused = False
        last: dict[str, int] = {}
        for spool, seq, _ in rows:
            last[spool] = max(last.get(spool, 0), seq)
        async with store.lock:
            for spool, seq in last.items():
                await store.forget_handed(spool, seq)
            await store.commit()
        log.info("took %d trap(s) a standby handed over into the spool", len(rows))


class Leader:
    """The leader's own watch: its heartbeat row, and the step-down.

    Two separate beats, so that neither waits on the other: a **ping** on a reader — the watchdog's
    evidence that the database is reachable, which must not wait for ``store.lock`` (a long
    maintenance pass holds it, and is no partition) — and the **row** on the writer, under the lock,
    whose failure also tells the store to reconnect and so to find out whether it still leads."""

    def __init__(self, store: Store, watchdog_s: float) -> None:
        self.store, self.watchdog_s = store, watchdog_s
        self.last_ok = time.monotonic()
        self._tasks: dict[str, asyncio.Task[None]] = {}

    def fresh(self) -> bool:
        """Whether the database answered lately: only then may this leader relabel a pod."""
        return time.monotonic() - self.last_ok < 3 * HEARTBEAT_S

    async def ping(self) -> None:
        with contextlib.suppress(*OPEN_ERRORS):  # unreachable: `last_ok` ages, that is all
            async with self.store.reading():
                if not await self.store.in_recovery():
                    self.last_ok = time.monotonic()

    async def row(self) -> None:
        since = self.store.led_since or time.time()
        try:
            async with self.store.lock:
                await self.store.report_instance(INSTANCE, "leader", since, __version__)
                await self.store.forget_instances(FORGET_AFTER_S, INSTANCE)
                await self.store.commit()
        except OPEN_ERRORS as exc:
            async with self.store.lock:
                with contextlib.suppress(*STORAGE_ERRORS):
                    await self.store.rollback()  # reconnects; raises if the lock went meanwhile
            if not isinstance(exc, STORAGE_ERRORS):
                log.warning("leader heartbeat refused: %s", exc)

    def _reason(self) -> str | None:
        beat = self._tasks.get("row")
        if self.store.instance_lost or (
            beat is not None
            and beat.done()
            and not beat.cancelled()
            and isinstance(beat.exception(), StoreRefusedError)
        ):
            return "another NetCoreNOC took the schema's instance lock: stepping down to standby"
        silent = time.monotonic() - self.last_ok
        if self.watchdog_s and silent > self.watchdog_s:
            return (
                f"the database has not been reached for {silent:.0f} s (NETCORENOC_WATCHDOG_S="
                f"{self.watchdog_s:g}): stepping down so that this process stops receiving traps"
            )
        return None

    async def watch(self) -> None:
        """Every second: lost, or silent too long? Then raise; the runner stops everything."""
        next_beat = 0.0
        try:
            while True:
                if (reason := self._reason()) is not None:
                    self.store.instance_lost = True  # nothing more is written or waited for
                    raise StepDownError(reason)
                if time.monotonic() >= next_beat:
                    next_beat = time.monotonic() + HEARTBEAT_S
                    for name, beat in (("ping", self.ping), ("row", self.row)):
                        task = self._tasks.get(name)
                        if task is None or task.done():
                            self._tasks[name] = asyncio.create_task(beat())
                await asyncio.sleep(1.0)
        finally:
            for task in self._tasks.values():
                task.cancel()

    def status(self) -> dict[str, Any]:
        """What Settings → Availability shows of this process."""
        return {
            "name": INSTANCE,
            "since": self.store.led_since,
            "watchdog_s": self.watchdog_s,
            "db_seen_s": round(time.monotonic() - self.last_ok, 1),
        }

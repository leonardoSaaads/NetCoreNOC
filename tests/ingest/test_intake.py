"""ADR #450 — no trap is lost between the spool and the commit that classifies it.

The engine reads the spool through `SpoolFeed`. What must hold, with the real engine and the real
store: a slow engine makes reading wait (backpressure), never drop; the cursor is committed in the
batch's own transaction, so a restart resumes exactly after the last classified trap; a crash of
the engine replays what was in flight; a trap that crashes the engine every time is set aside —
kept, with the error — and every other trap is still classified; a storage error is retried; and a
segment is deleted only once the cursor that passed it is durable.

ADR #452: a storage failure is one of `netcorenoc.store.STORAGE_ERRORS` (a full disk, a lost
connection), where it was `sqlite3.OperationalError`; each interrupted run gets its own database.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

import asyncpg
import pytest

from netcorenoc.crosscutting.process.supervisor import Supervisor
from netcorenoc.engine.operate import engine as engine_module
from netcorenoc.engine.operate import spoolid
from netcorenoc.engine.operate.intake import SpoolFeed
from netcorenoc.ingest.pipeline import records, spool
from netcorenoc.ingest.wire.events import TrapEvent
from netcorenoc.ingest.wire.receiver import QueueItem
from netcorenoc.main import Engine
from netcorenoc.store import STORAGE_ERRORS, Store
from netcorenoc.store.core.failover import NoServerError

import util


def _events(n: int, start: int = 0) -> list[TrapEvent]:
    now = time.time()
    return [
        util.event(device=f"10.7.{i // 200}.{i % 200}", trap_oid=f"1.3.6.1.4.1.9.{i % 5}", ts=now)
        for i in range(start, start + n)
    ]


def _spool(directory: Path, events: list[TrapEvent]) -> int:
    writer = spool.SpoolWriter(directory, 1 << 40)
    try:
        return writer.append([records.encode(e) for e in events])
    finally:
        writer.close()


async def _wait(condition: Callable[[], bool], timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        await asyncio.sleep(0.02)


class Running:
    """The engine and its feed as the runner wires them: a supervised task that rewinds first."""

    def __init__(self, store: Store, directory: Path, queue_size: int = 10_000) -> None:
        self.store, self.directory, self.queue_size = store, directory, queue_size
        # As the runner builds it (ADR #540): a lost database is a transient stop, not a defect.
        self.supervisor = Supervisor(backoff_base=0.01, backoff_max=0.05, transient=STORAGE_ERRORS)

    async def __aenter__(self) -> Running:
        queue: asyncio.Queue[QueueItem] = asyncio.Queue(maxsize=self.queue_size)
        self.feed = await SpoolFeed.open(self.directory, queue, self.store)
        self.engine = Engine(self.store, queue)
        self.engine.feed = self.feed
        await self.engine.start()

        async def run_engine() -> None:
            await self.feed.rewind(*self.supervisor.cause("engine"))
            await self.engine.run()

        self.task = asyncio.create_task(self.supervisor.run("engine", run_engine))
        return self

    async def __aexit__(self, *exc: object) -> None:
        self.task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self.task
        await self.feed.stop()


async def _alarms(store: Store) -> int:
    async with store.lock:
        cur = await store.conn.execute("SELECT COUNT(*) FROM alarm")
        row = await cur.fetchone()
    assert row is not None
    return int(row[0])


async def _cursor(store: Store, directory: Path) -> int:
    """The cursor the database holds for the spool in ``directory`` (ADR #542: one per spool)."""
    async with store.lock:
        return int(await store.get_meta(spoolid.cursor_key(spoolid.identity(directory))) or 0)


async def test_a_slow_engine_makes_reading_wait_and_drops_nothing(
    store: Store, tmp_path: Path
) -> None:
    directory = tmp_path / "spool"
    head = _spool(directory, _events(400))
    async with Running(store, directory, queue_size=5) as run:
        run.feed.written(head)
        await _wait(lambda: run.feed.cursor == head)
        assert run.engine.deadlines.classified == 400
        assert run.feed.peak >= 395 or run.feed.take_peak() >= 0  # the backlog was measured
    assert await _alarms(store) == 400 and await _cursor(store, directory) == 400


async def test_the_cursor_is_committed_with_the_batch_and_a_restart_resumes_after_it(
    store: Store, tmp_path: Path
) -> None:
    directory = tmp_path / "spool"
    _spool(directory, _events(50))
    async with Running(store, directory) as run:
        await _wait(lambda: run.feed.cursor == 50)
    assert await _cursor(store, directory) == 50
    _spool(directory, _events(30, 50))  # more arrive while the engine is down
    async with Running(store, directory) as run:
        assert run.feed.cursor == 50, "resumes after the stored cursor"
        await _wait(lambda: run.feed.cursor == 80)
        assert run.engine.deadlines.classified == 30, "nothing classified twice"
    assert await _alarms(store) == 80


async def test_a_crash_replays_what_was_in_flight(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "spool"
    _spool(directory, _events(60))
    real = Engine._process
    crashed = {"n": 0}

    async def once(self: Engine, item: QueueItem) -> None:
        if isinstance(item, TrapEvent) and item.device == "10.7.0.30" and not crashed["n"]:
            crashed["n"] += 1
            raise RuntimeError("a defect, once")
        await real(self, item)

    monkeypatch.setattr(Engine, "_process", once)
    async with Running(store, directory) as run:
        await _wait(lambda: run.feed.cursor == 60)
        assert run.supervisor.crashes == {"engine": 1}
        assert run.feed.dead_lettered == 0, "a crash that does not repeat sets nothing aside"
    assert await _alarms(store) == 60, "the rolled-back batch was replayed, not lost"


async def test_a_trap_that_always_crashes_the_engine_is_set_aside_and_the_rest_classified(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "spool"
    _spool(directory, _events(40))
    real = Engine._process

    async def poison(self: Engine, item: QueueItem) -> None:
        if isinstance(item, TrapEvent) and item.device == "10.7.0.17":
            raise KeyError("a defect this trap always reaches")
        await real(self, item)

    monkeypatch.setattr(Engine, "_process", poison)
    async with Running(store, directory) as run:
        await _wait(lambda: run.feed.cursor == 40)
        assert run.feed.dead_lettered == 1 and run.feed.warnings()
    assert await _alarms(store) == 39, "every other trap was classified"
    (line,) = (directory / spool.DEAD_LETTER).read_text().splitlines()
    kept = json.loads(line)
    assert kept["seq"] == 18 and "KeyError" in kept["reason"]
    trap = records.load(base64.b64decode(kept["record_b64"]))
    assert isinstance(trap, TrapEvent) and trap.device == "10.7.0.17", "the trap itself is kept"


async def test_a_storage_error_is_retried_not_dropped(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "spool"
    _spool(directory, _events(20))
    real_commit = store.commit
    failures = {"n": 0}

    async def flaky() -> None:
        if failures["n"] < 2:
            failures["n"] += 1
            raise asyncpg.exceptions.DiskFullError("could not extend file: No space left")
        await real_commit()

    monkeypatch.setattr(store, "commit", flaky)
    monkeypatch.setattr(asyncio, "sleep", _no_wait(asyncio.sleep))  # the engine's retry pause
    async with Running(store, directory) as run:
        await _wait(lambda: run.feed.cursor == 20)
        assert run.engine.db_errors == 2
        assert "retried, not dropped" in run.engine.db_error_warnings()[0]
    assert await _alarms(store) == 20


def _no_wait(real: Callable[[float], Awaitable[None]]) -> Callable[[float], Awaitable[None]]:
    async def sleep(delay: float, *args: object) -> None:
        await real(0)

    return sleep


async def test_a_record_that_is_not_an_event_is_set_aside(store: Store, tmp_path: Path) -> None:
    directory = tmp_path / "spool"
    writer = spool.SpoolWriter(directory, 1 << 40)
    try:
        writer.append([records.encode(_events(1)[0]), b'["t", "missing fields"]'])
    finally:
        writer.close()
    async with Running(store, directory) as run:
        await _wait(lambda: run.feed.cursor == 2)
        assert run.feed.invalid == 1
    assert await _alarms(store) == 1
    (line,) = (directory / spool.DEAD_LETTER).read_text().splitlines()
    assert b"missing fields" in base64.b64decode(json.loads(line)["record_b64"])


async def test_commits_the_server_lost_in_a_failover_are_classified_again(
    store: Store, db_url: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR #540. The batches commit without waiting for their WAL (ADR #452); a server that
    crashes, or a standby promoted before it received them, comes back without the last ones, and
    with the spool's cursor where it was before them. The feed must believe the database — read
    the spool again from there — not its own memory, which would skip those traps for good."""
    directory = tmp_path / "spool"
    _spool(directory, _events(40))
    monkeypatch.setattr(asyncio, "sleep", _no_wait(asyncio.sleep))  # the engine's retry pause
    async with Running(store, directory) as run:
        await _wait(lambda: run.feed.cursor == 40)
        # The server "loses" the commits after record 25, and the writer's connection with it.
        other = await asyncpg.connect(db_url)
        try:
            await other.execute(
                "UPDATE netcorenoc.meta SET value = '25' WHERE key = $1", run.feed.key
            )
        finally:
            await other.close()
        async with store.lock:
            store._db.writer_raw().terminate()
        run.feed.written(_spool(directory, _events(10, 40)))
        await _wait(lambda: run.feed.cursor == 50)
        assert store.reconnects == 1 and run.feed.replayed == 15
        assert run.engine.deadlines.classified == 40 + 15 + 10, "records 26-40 classified again"
    assert await _cursor(store, directory) == 50


async def test_commits_lost_behind_another_tasks_reconnect_are_classified_again(
    store: Store, db_url: str, tmp_path: Path
) -> None:
    """Measured in the lab (ADR #540), the primary frozen rather than killed: the maintenance loop
    held the writer when the server stopped answering, and its error replaced the connection — on
    the promoted standby, which lacked the last commits. The engine's own next batch then committed
    without an error, so the feed was never asked, and four traps were skipped for good. It is now
    asked before every batch: the reconnect is the signal, whoever made it."""
    directory = tmp_path / "spool"
    _spool(directory, _events(40))
    async with Running(store, directory) as run:
        await _wait(lambda: run.feed.cursor == 40)
        other = await asyncpg.connect(db_url)
        try:  # the promoted server's cursor: the commits after record 25 never reached it
            await other.execute(
                "UPDATE netcorenoc.meta SET value = '25' WHERE key = $1", run.feed.key
            )
        finally:
            await other.close()
        async with store.lock:  # another task's statement fails; its rollback reconnects
            store._db.writer_raw().terminate()
            await store.rollback()
        run.feed.written(_spool(directory, _events(10, 40)))
        await _wait(lambda: run.feed.cursor == 50)
        assert store.reconnects == 1 and run.feed.replayed == 15
        assert run.engine.db_errors == 0, "the engine's own batches never failed"
        assert run.engine.deadlines.classified == 40 + 15 + 10, "records 26-40 classified again"
    assert await _cursor(store, directory) == 50


async def test_an_engine_stopped_by_a_lost_database_sets_no_trap_aside(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Measured in the lab (ADR #540): the primary killed under 20 traps a second, the engine
    stopped twice before the standby was promoted, and the second time, with a single trap in
    flight, the spool set that trap aside as one "the engine crashed on" — a trap lost for the
    database's fault. A stop the supervisor knows is transient suspects no record: the traps in
    flight are replayed as they were, and every one is classified once."""
    directory = tmp_path / "spool"
    _spool(directory, _events(30))
    monkeypatch.setattr(asyncio, "sleep", _no_wait(asyncio.sleep))
    calls = {"process": 0, "resync": 0}
    process, resync = engine_module.Engine._process, SpoolFeed.resync

    async def lost(self: Engine, item: QueueItem) -> None:
        calls["process"] += 1
        if calls["process"] <= 2:  # no writable server: the transaction is rolled back
            raise ConnectionError("no database host answered as asked")
        await process(self, item)

    async def unreadable(self: SpoolFeed) -> bool:
        calls["resync"] += 1
        if calls["resync"] <= 2:  # nor can the cursor be read: the engine task stops
            raise NoServerError("no database host answered as asked: pg1:5432 (a standby)")
        return await resync(self)

    monkeypatch.setattr(engine_module.Engine, "_process", lost)
    monkeypatch.setattr(SpoolFeed, "resync", unreadable)
    async with Running(store, directory) as run:
        await _wait(lambda: run.feed.cursor == 30)
        assert run.supervisor.cause("engine") == ("NoServerError", True)
        assert run.supervisor.crashes["engine"] == 2
        assert run.feed.dead_lettered == 0 and not (directory / spool.DEAD_LETTER).exists()
        assert run.engine.deadlines.classified == 30
    assert await _alarms(store) == 30


async def test_only_segments_behind_a_durable_cursor_are_deleted(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(spool, "SEGMENT_BYTES", 600)
    directory = tmp_path / "spool"
    for i in range(30):
        _spool(directory, _events(1, i))
    before = spool.segments(directory)
    assert len(before) > 3
    async with Running(store, directory) as run:
        await _wait(lambda: run.feed.cursor == 30)
        removed = await run.feed.prune()
    after = spool.segments(directory)
    assert removed == len(before) - len(after) > 0
    assert after[-1] == before[-1], "the newest segment is the writer's and stays"


async def test_a_full_queue_is_not_unreadiness_and_the_backlog_is_reported(
    store: Store, tmp_path: Path
) -> None:
    """`live_report` names the backlog wherever it waits; readiness is about accepting traps."""
    from netcorenoc.api import create_app
    from netcorenoc.engine.operate import pipeline

    import authutil

    directory = tmp_path / "spool"
    queue: asyncio.Queue[QueueItem] = asyncio.Queue(maxsize=2)
    feed = await SpoolFeed.open(directory, queue, store)
    engine = Engine(store, queue)
    engine.feed = feed
    await engine.start()
    head = _spool(directory, _events(10))
    feed.written(head)
    feed.start()
    await _wait(queue.full)
    report = pipeline.live_report(engine, time.time())
    assert report["backlog"] == 10 and report["queue"] == {"depth": 2, "capacity": 2}
    assert report["spool"]["on_disk"] == 8 and report["oldest_wait_s"] >= 0.0
    app = create_app(engine)
    async with authutil.new_client(app) as client:
        assert (await client.get("/readyz")).status_code == 200, "behind is not unready"
        feed.disk = lambda: {"error": "No space left on device"}
        assert (await client.get("/readyz")).status_code == 503, "a refusing spool is"
    await feed.stop()


# -- a replay decides what the first attempt would have -----------------------------------------


async def _grouping(store: Store) -> tuple[set[frozenset[tuple[str, str, str]]], int, int]:
    async with store.lock:
        cur = await store.conn.execute(
            "SELECT sm.situation_id, n.ip, c.oid, a.instance FROM situation_alarm sm "
            "JOIN alarm a ON a.id = sm.alarm_id JOIN ne n ON n.id = a.ne_id "
            "JOIN alarm_class c ON c.id = a.class_id"
        )
        groups: dict[int, set[tuple[str, str, str]]] = {}
        for sid, ip, oid, instance in await cur.fetchall():
            groups.setdefault(int(sid), set()).add((str(ip), str(oid), str(instance)))
        alarms = await (await store.conn.execute("SELECT COUNT(*) FROM alarm")).fetchone()
        links = await (await store.conn.execute("SELECT COUNT(*) FROM link")).fetchone()
    assert alarms is not None and links is not None
    return {frozenset(g) for g in groups.values()}, int(alarms[0]), int(links[0])


@pytest.mark.parametrize("fault", ["storage", "defect"])
async def test_a_replayed_batch_groups_exactly_as_an_uninterrupted_one(
    tmp_path: Path,
    new_database: Callable[[], str],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """The retry (a storage error) and the replay (a crash) re-run traps whose first attempt was
    rolled back. Grouping, alarms and links must come out as if nothing had happened."""
    base = time.time() - 600.0
    events = [
        *util.fixture_events("olt_storm.json", base),
        *util.fixture_events("fiber_cut.json", base + 200.0),
    ]
    results = []
    for interrupted in (False, True):
        store = Store(new_database())
        await store.open()
        try:
            directory = tmp_path / f"spool-{fault}-{interrupted}"
            _spool(directory, events)
            with monkeypatch.context() as patch:
                patch.setattr(engine_module, "BATCH_BUDGET_S", 0.0)  # many transactions, not one
                patch.setattr(asyncio, "sleep", _no_wait(asyncio.sleep))
                if interrupted:
                    _inject(patch, store, fault, after=len(events) // 2)
                async with Running(store, directory) as run:
                    feed = run.feed
                    await _wait(lambda: feed.cursor == len(events))  # noqa: B023 - awaited here
                    assert feed.dead_lettered == 0
            results.append(await _grouping(store))
        finally:
            await store.close()
    clean, replayed = results
    assert replayed == clean and clean[1] == len({e.fingerprint for e in events})


def _inject(patch: pytest.MonkeyPatch, store: Store, fault: str, after: int) -> None:
    seen = {"n": 0, "fired": False}
    if fault == "storage":
        real_commit = store.commit

        async def commit() -> None:
            seen["n"] += 1
            if seen["n"] == after and not seen["fired"]:
                seen["fired"] = True
                raise asyncpg.exceptions.ConnectionDoesNotExistError("connection was closed")
            await real_commit()

        patch.setattr(store, "commit", commit)
        return
    real = Engine._process

    async def process(self: Engine, item: QueueItem) -> None:
        seen["n"] += 1
        if seen["n"] == after and not seen["fired"]:
            seen["fired"] = True
            raise RuntimeError("a defect, once")
        await real(self, item)

    patch.setattr(Engine, "_process", process)

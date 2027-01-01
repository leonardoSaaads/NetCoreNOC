from __future__ import annotations

import asyncio
import faulthandler
import os
import subprocess  # nosec B404 - runs this interpreter
import sys

import pytest

from netcorenoc.ingest.wire.events import QuarantinedPacket
from netcorenoc.ingest.wire.receiver import QueueItem
from netcorenoc.main import GAP_CLOSE_S, Engine, FlapDetector, GapTracker, Settings
from netcorenoc.store import Store

import util
from util import run_engine_until


def test_settings_from_env_defaults() -> None:
    settings = Settings.from_env()
    assert settings.trap_port == 162
    assert settings.allowlist == ""


def test_settings_from_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NETCORENOC_TRAP_PORT", "1162")
    monkeypatch.setenv("NETCORENOC_ALLOWLIST", "10.0.0.0/8")
    settings = Settings.from_env()
    assert settings.trap_port == 1162
    assert settings.allowlist == "10.0.0.0/8"


def test_effective_settings_say_where_each_value_came_from_and_hide_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Settings → System lists every variable with its origin; a password never leaves the process,
    neither inside a URL nor as a file path, and secret inputs say only whether they are set."""
    monkeypatch.setenv("NETCORENOC_TRAP_PORT", "1162")
    monkeypatch.setenv("NETCORENOC_DATABASE_URL", "postgresql://noc:hunter2@db:5432/noc")
    monkeypatch.setenv("NETCORENOC_SECRET_KEY_FILE", "/run/secrets/key")
    monkeypatch.setenv("NETCORENOC_SMTP_PASSWORD", "hunter2")
    rows = {row["name"]: row for row in Settings.from_env().effective()}
    assert rows["NETCORENOC_TRAP_PORT"] == {
        "name": "NETCORENOC_TRAP_PORT",
        "value": 1162,
        "origin": "env",
    }
    assert rows["NETCORENOC_HTTP_PORT"]["origin"] == "default"
    assert "hunter2" not in repr(rows)
    assert rows["NETCORENOC_SECRET_KEY_FILE"]["value"] == "set"
    assert rows["NETCORENOC_SMTP_PASSWORD"] == {
        "name": "NETCORENOC_SMTP_PASSWORD",
        "value": "set",
        "origin": "env",
    }
    assert rows["NETCORENOC_TLS_KEY"]["value"] == ""


async def test_gap_tracker_opens_persists_and_audits(store: Store) -> None:
    """§5.6: a gap opens on the first drop, stays open while drops continue, and closes
    (persisting an ingest_gap row) only after GAP_CLOSE_S with no further drops."""
    tracker = GapTracker()
    tracker.observe("queue_full", 40, now=100.0)
    assert tracker.snapshot() and tracker.snapshot()[0]["dropped"] == 40
    async with store.lock:
        assert await tracker.flush(store, now=105.0) == []  # still within GAP_CLOSE_S
        tracker.observe("queue_full", 10, now=106.0)  # more drops extend the gap
        closed = await tracker.flush(store, now=106.0 + GAP_CLOSE_S + 1)
        await store.commit()
    assert len(closed) == 1 and closed[0][0] == "queue_full"
    gaps = await store.list_ingest_gaps(10)
    assert len(gaps) == 1
    assert gaps[0]["dropped"] == 50 and gaps[0]["reason"] == "queue_full"
    assert gaps[0]["started_at"] == 100.0 and gaps[0]["ended_at"] == 106.0
    assert not tracker.snapshot()  # closed, no longer open


async def test_engine_maintenance_records_queue_full_gap(store: Store) -> None:
    """The engine folds the receiver's cumulative drop counter into a durable gap and
    audits it as a system action, without touching the trap path."""
    engine = Engine(store, asyncio.Queue())
    await engine.start()
    dropped = {"n": 0}
    engine.dropped_provider = lambda: dropped["n"]

    dropped["n"] = 25  # the receiver shed 25 traps under load
    await engine.maintenance(now=1000.0, retention_days=365.0)
    assert engine.gap.snapshot()[0]["dropped"] == 25  # gap open, surfaced live

    await engine.maintenance(now=1000.0 + GAP_CLOSE_S + 1, retention_days=365.0)  # no new drops
    gaps = await store.list_ingest_gaps(10)
    assert len(gaps) == 1 and gaps[0]["dropped"] == 25 and gaps[0]["reason"] == "queue_full"
    async with store.lock:
        cur = await store.conn.execute(
            "SELECT actor, outcome FROM audit_log WHERE action='ingest.gap'"
        )
        rows = list(await cur.fetchall())
    assert rows and rows[0]["actor"] == "system" and rows[0]["outcome"] == "ok"


def test_flap_detector_flags_periodic_reactivation() -> None:
    detector = FlapDetector()
    fingerprint = ("10.0.0.1", "1.3.6.1.6.3.1.1.5.3", "7")
    verdicts = [detector.observe(fingerprint, ts=float(i * 30)) for i in range(8)]
    assert verdicts[-1] is True
    assert verdicts[0] is False


def test_flap_detector_ignores_irregular_raises() -> None:
    detector = FlapDetector()
    fingerprint = ("10.0.0.1", "1.3.6.1.6.3.1.1.5.3", "7")
    times = [0.0, 3.0, 400.0, 401.0, 800.0, 2000.0, 2001.0, 2500.0]
    assert not any(detector.observe(fingerprint, ts) for ts in times)


def test_flap_detector_resets_after_quiet_gap() -> None:
    detector = FlapDetector()
    fingerprint = ("10.0.0.1", "1.3.6.1.6.3.1.1.5.3", "7")
    for i in range(6):
        detector.observe(fingerprint, ts=float(i * 30))
    assert detector.observe(fingerprint, ts=30_000.0) is False
    assert len(detector.history[fingerprint]) == 1


def test_flap_detector_treats_simultaneous_burst_as_storm() -> None:
    detector = FlapDetector()
    fingerprint = ("10.0.0.1", "1.3.6.1.4.1.9.1", "")
    assert not any(detector.observe(fingerprint, ts=5.0) for _ in range(10))


async def test_driving_the_engine_returns_once_its_last_batch_has_committed(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR #534, seen under pytest-xdist: `run_engine_until` stopped the engine 50 ms after the last
    event was counted — counted inside the batch, before the situations' names were written and the
    batch committed — so on a loaded machine the batch was cancelled and the test read a history
    with its last batch missing. It now waits for the batch's lock, however long the commit
    takes."""
    queue: asyncio.Queue[QueueItem] = asyncio.Queue()
    engine = Engine(store, queue)
    flush = engine.upkeep.flush

    async def slow(target: Store) -> None:
        await asyncio.sleep(0.3)  # a commit slower than the old 50 ms of grace
        await flush(target)

    monkeypatch.setattr(engine.upkeep, "flush", slow)
    queue.put_nowait(util.event(device="10.0.0.1", ts=100.0))
    await run_engine_until(engine, queue, count=1)
    async with store.reading():  # another connection: only what was committed
        assert (await store.stats())["active_alarms"] == 1, "the batch was cut off, uncommitted"


async def test_engine_persists_dedups_and_quarantines(store: Store) -> None:
    queue: asyncio.Queue[QueueItem] = asyncio.Queue()
    engine = Engine(store, queue)
    queue.put_nowait(util.event(device="10.0.0.1", ts=100.0))
    queue.put_nowait(util.event(device="10.0.0.1", ts=101.0))
    queue.put_nowait(util.event(device="10.0.0.2", trap_oid=util.HUAWEI_TRAP, ts=102.0))
    queue.put_nowait(QuarantinedPacket(source="10.9.9.9", raw=b"z", reason="r", ts=103.0))
    await run_engine_until(engine, queue, count=3)
    stats = await store.stats()
    assert stats["devices"] == 2
    assert stats["active_alarms"] == 2
    assert stats["quarantined"] == 1
    cur = await store.conn.execute("SELECT count FROM alarm ORDER BY id LIMIT 1")
    row = await cur.fetchone()
    assert row is not None and row["count"] == 2
    assert engine.latency_p95() > 0.0


async def test_engine_demotes_flapping_fingerprint(store: Store) -> None:
    queue: asyncio.Queue[QueueItem] = asyncio.Queue()
    engine = Engine(store, queue)
    engine.flap.min_raises = 3
    for cycle in range(4):
        queue.put_nowait(util.event(ts=1000.0 + cycle * 30))
        await run_engine_until(engine, queue, count=cycle + 1)
        await store.conn.execute("UPDATE alarm SET status='cleared'")
        await store.commit()
    cur = await store.conn.execute("SELECT is_flapping FROM alarm")
    row = await cur.fetchone()
    assert row is not None and row["is_flapping"] == 1


async def test_a_stop_is_bounded_and_a_second_signal_ends_it_at_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ADR #498: the soak's stop under a storm never finished and held the schema's lock for an
    hour. The first signal cancels the run under a watchdog that dumps every stack and exits; a
    second one does both at once."""
    import netcorenoc.main as entry

    armed: list[float] = []
    dumped: list[bool] = []
    monkeypatch.setattr(
        faulthandler,
        "dump_traceback_later",
        lambda s, **kw: armed.append(s) if kw.get("exit") else None,
    )
    monkeypatch.setattr(
        faulthandler, "dump_traceback", lambda all_threads: dumped.append(all_threads)
    )

    def gone(code: int) -> None:
        raise SystemExit(code)

    monkeypatch.setattr(os, "_exit", gone)
    task = asyncio.get_running_loop().create_task(asyncio.sleep(3600))
    stop = entry._stopper(task)
    stop()
    await asyncio.sleep(0)
    assert task.cancelled()
    assert armed == [entry.STOP_LIMIT_S] and not dumped
    with pytest.raises(SystemExit) as ended:
        stop()
    assert ended.value.code == 1 and dumped == [True]


@pytest.mark.parametrize(
    ("ends", "code"),
    [
        ("raise asyncio.CancelledError", 0),
        ("raise entry.StepDownError('the lock is lost')", 2),
        ("raise ValueError('a defect')", 1),
    ],
)
def test_the_end_does_not_wait_for_an_answer_nobody_needs(ends: str, code: int) -> None:
    """Found in the lab: the stop was done, and the process stayed for as long as an agent's model
    took to answer. A leader that had stepped down stayed too, with nothing to end it."""
    script = f"""
import asyncio, time
import netcorenoc.main as entry

async def run(settings):
    asyncio.get_running_loop().run_in_executor(None, time.sleep, 60)
    await asyncio.sleep(0.05)
    {ends}

entry.run = run
entry.main([])
"""
    ended = subprocess.run(  # nosec B603 - this test's own script
        [sys.executable, "-c", script], capture_output=True, text=True, timeout=30, check=False
    )
    assert ended.returncode == code, ended.stderr
    assert "without waiting for an answer" in ended.stderr + ended.stdout
    assert ("a defect" in ended.stderr) is (code == 1), "a defect still leaves its traceback"

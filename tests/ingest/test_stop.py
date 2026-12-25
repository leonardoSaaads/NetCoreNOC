"""ADR #563 — a stop loses no trap: every record the spool's cursor passes was classified.

Found on k3s: a pod deleted while 120 traps a second arrived lost 41 of 3000. The engine's task was
cancelled inside a batch; that batch was gone from the queue and never committed; and the drain that
follows committed the next one, whose cursor passed over it. The spool then deleted the segment. A
restart during an upgrade does the same, so this is the ordinary stop, not a crash.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from pathlib import Path

import pytest
import test_intake as intake

from netcorenoc.engine.operate import engine as engine_module
from netcorenoc.ingest.wire.receiver import QueueItem
from netcorenoc.store import Store


@pytest.fixture(autouse=True)
def _small_batches(monkeypatch: pytest.MonkeyPatch) -> None:
    """Batches of 60, so 200 traps are several of them."""
    monkeypatch.setattr(engine_module, "BATCH_SIZE", 60)


async def _stop(run: intake.Running) -> None:
    """What `runner._serve` does once the receiver is closed: cancel, stop the feed, drain."""
    run.task.cancel()
    await run.feed.stop()
    await asyncio.gather(run.task, return_exceptions=True)
    await run.engine.drain(deadline_s=5.0)


async def _classified(store: Store) -> int:
    async with store.lock:
        cur = await store.conn.execute("SELECT COALESCE(SUM(count), 0) FROM alarm")
        row = await cur.fetchone()
    assert row is not None
    return int(row[0])


async def _stopped_at(
    store: Store, directory: Path, moment: Callable[[intake.Running], Awaitable[None]]
) -> None:
    head = intake._spool(directory, intake._events(200))
    async with intake.Running(store, directory, queue_size=150) as run:
        run.feed.written(head)
        await moment(run)
        await _stop(run)
    # The invariant, right after the stop: the cursor passed exactly what is in the database.
    assert await _classified(store) == await intake._cursor(store, directory)
    async with intake.Running(store, directory) as again:
        await intake._wait(lambda: again.feed.cursor == head)
    assert await _classified(store) == 200, "every trap once: none lost, none counted twice"


async def test_a_stop_inside_a_batch_loses_none_of_it(store: Store, tmp_path: Path) -> None:
    """Cancelled while a trap is being written, with more waiting on the queue behind the batch."""

    async def inside(run: intake.Running) -> None:
        process, seen, reached = run.engine._process, 0, asyncio.Event()

        async def slow(item: QueueItem) -> None:
            nonlocal seen
            seen += 1
            if seen == 40:
                reached.set()
                await asyncio.sleep(0.05)
            await process(item)

        run.engine._process = slow  # type: ignore[method-assign]
        await reached.wait()
        assert run.engine.queue.qsize() > 0, "the next batch is what used to pass over this one"

    await _stopped_at(store, tmp_path / "spool", inside)


async def test_a_stop_inside_the_commit_counts_no_trap_twice(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cancelled during COMMIT, the server may have taken it: the batch must not run again."""

    async def committing(run: intake.Running) -> None:
        commit, reached = store.commit, asyncio.Event()

        async def slow() -> None:
            await commit()
            reached.set()
            await asyncio.sleep(0.05)

        monkeypatch.setattr(store, "commit", slow)
        await reached.wait()
        monkeypatch.setattr(store, "commit", commit)

    await _stopped_at(store, tmp_path / "spool", committing)


async def test_a_batch_that_never_ends_does_not_hold_the_stop(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A database that stopped answering: after the grace the batch is given up, rolled back whole,
    and left in the spool for the next start."""
    monkeypatch.setattr(engine_module, "STOP_GRACE_S", 0.1)

    async def stuck(run: intake.Running) -> None:
        process, seen, reached = run.engine._process, 0, asyncio.Event()

        async def hang(item: QueueItem) -> None:
            nonlocal seen
            seen += 1
            if seen == 40:
                reached.set()
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(asyncio.Event().wait(), 30)
            await process(item)

        run.engine._process = hang  # type: ignore[method-assign]
        await reached.wait()

    started = asyncio.get_running_loop().time()
    await _stopped_at(store, tmp_path / "spool", stuck)
    assert asyncio.get_running_loop().time() - started < 20


async def test_a_batch_that_comes_again_from_the_spool_is_not_drained_too(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After a failover the feed reads again from the database's cursor (ADR #540): what the engine
    held is among those records, so a stop right after must not classify it a second time."""
    directory = tmp_path / "spool"
    head = intake._spool(directory, intake._events(50))
    async with intake.Running(store, directory) as run:
        held: list[int] = []

        async def resync() -> bool:
            held.append(len(run.engine.in_hand))
            return True

        monkeypatch.setattr(run.feed, "resync", resync)
        run.feed.written(head)
        await intake._wait(lambda: sum(held) == 50)
        await asyncio.sleep(0)
        assert run.engine.in_hand == []
        await _stop(run)
    assert await _classified(store) == 0

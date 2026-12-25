"""The operational retention sweep a batch at a time (ADR #545).

The claims: batches of any size collect exactly what one sweep did, walking past the situations
kept for a label rather than re-reading them; a pass out of budget stops and the next goes on from
where it stopped; a batch that runs past its statement timeout is rolled back, walked again and the
next is smaller; and the timeout is real — the server cancels a statement that runs longer.
"""

from __future__ import annotations

import asyncpg
import pytest

from netcorenoc.engine.operate import pruning
from netcorenoc.ingest.wire.events import QuarantinedPacket
from netcorenoc.store import Store
from netcorenoc.store.upkeep.retention import PruneCursor

import util

NOW, KEEP_S = 100_000.0, 1_000.0


async def _backlog(store: Store) -> tuple[int, int]:
    """Twelve old resolved situations (three kept for a label), their cleared alarms, quarantine
    and one alarm still in an open situation. Returns (labelled situation, alarm that stays)."""
    labelled = 0
    async with store.lock:
        for n in range(12):
            event = await store.ingest(util.event(device=f"10.0.1.{n}", ts=100.0))
            await store.clear_alarm(event.device_id, event.class_id, "", ts=150.0)
            sid = await store.create_situation(ts=100.0)
            await store.add_alarm_to_situation(sid, event.alarm_id)
            await store.close_situation(sid, ts=200.0)
            if n % 4 == 0:
                recorded = await store.add_feedback(sid, "confirm", 210.0, principal_ref="u:1")
                assert recorded.id is not None
                labelled = sid
        live = await store.ingest(util.event(device="10.0.2.1", ts=100.0))
        await store.add_alarm_to_situation(await store.create_situation(ts=100.0), live.alarm_id)
        for n in range(5):
            await store.quarantine_packet(
                QuarantinedPacket(source="10.9.9.9", raw=b"x", reason=f"r{n}", ts=100.0)
            )
        await store.commit()
    return labelled, live.alarm_id


async def _left(store: Store, table: str) -> int:
    cur = await store.conn.execute(f"SELECT count(*) FROM {table}")  # nosec B608 - test literal
    return int((await cur.fetchone())[0])  # type: ignore[index]


@pytest.mark.parametrize("batch", [2, 5, 1000])
async def test_batches_of_any_size_collect_what_one_sweep_did(store: Store, batch: int) -> None:
    labelled, live = await _backlog(store)
    pruner = pruning.Pruner(batch=batch)
    assert await pruner.run(store, NOW, KEEP_S)
    assert await _left(store, "situation") == 3 + 1, "the labelled shells and the open one stay"
    assert await _left(store, "situation_alarm") == 1, "only the open situation's"
    assert await _left(store, "quarantine") == 0
    async with store.lock:
        cur = await store.conn.execute("SELECT id FROM alarm")
        assert [int(r[0]) for r in await cur.fetchall()] == [live]
        assert await store.situation_detail(labelled) is not None
    async with store.lock:  # nothing left: the next sweep finds nothing
        assert await store.prune(NOW, KEEP_S) == {"situations": 0, "alarms": 0, "quarantine": 0}


async def test_a_pass_out_of_budget_stops_and_the_next_goes_on(store: Store) -> None:
    await _backlog(store)
    pruner = pruning.Pruner(batch=2)
    assert not await pruner.run(store, NOW, KEEP_S, budget_s=0.0), "one batch, then out of time"
    assert pruner.cursor == PruneCursor(step=0, after=pruner.cursor.after) and pruner.cursor.after
    passes = 1
    while not await pruner.run(store, NOW, KEEP_S, budget_s=0.0):  # one batch a pass
        passes += 1
        assert passes < 50, "the sweep never finished"
    assert passes >= 6, "twelve situations two at a time take several passes"
    assert pruner.cursor == PruneCursor(), "a finished sweep starts the next from the beginning"
    assert await _left(store, "quarantine") == 0 and await _left(store, "situation") == 4


async def test_a_batch_past_its_timeout_is_walked_again_smaller(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _backlog(store)
    real = store.prune_batch
    sizes: list[int] = []

    async def slow_once(cutoff: float, cursor: PruneCursor, limit: int = 1000) -> dict[str, int]:
        sizes.append(limit)
        got = await real(cutoff, cursor, limit)
        if len(sizes) == 2:  # the second batch: its work done, then cancelled
            raise asyncpg.exceptions.QueryCanceledError("canceling statement due to timeout")
        return got

    monkeypatch.setattr(store, "prune_batch", slow_once)
    pruner = pruning.Pruner(batch=4)
    assert await pruner.run(store, NOW, KEEP_S)
    assert sizes[:3] == [4, 4, 2], "the cancelled batch is walked again, half the size"
    assert pruner.batch == 2
    assert await _left(store, "situation") == 4 and await _left(store, "situation_alarm") == 1


async def test_the_statement_timeout_is_the_servers(store: Store) -> None:
    async with store.lock:
        await store.limit_statements(50)
        with pytest.raises(asyncpg.exceptions.QueryCanceledError):
            await store.conn.execute("SELECT pg_sleep(1)")
        await store.rollback()
        cur = await store.conn.execute("SHOW statement_timeout")
        assert (await cur.fetchone())[0] != "50ms", "SET LOCAL ends with its transaction"  # type: ignore[index]
        await store.rollback()

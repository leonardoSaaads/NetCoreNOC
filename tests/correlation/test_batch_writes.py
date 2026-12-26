"""ADR #578: what a batch writes once is what a write per trap would have left, merges included."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from typing import Any

import pytest

from netcorenoc.engine.operate.engine import Engine
from netcorenoc.ingest.wire.events import TrapEvent
from netcorenoc.store import Store

import util

T = 1_800_000_000.0
WRITTEN = {
    "situation": "SELECT id, status, resolution, updated_at, closed_at, merged_into, root_alarm_id "
    "FROM situation ORDER BY id",
    "link": "SELECT id, situation_id, alarm_a, alarm_b, score, created_at FROM link ORDER BY id",
    "member": "SELECT situation_id, alarm_id FROM situation_alarm ORDER BY 1, 2",
}


def _stream(rnd: random.Random) -> list[TrapEvent]:
    """Incidents that start apart, on elements of their own, and grow into one another."""
    out, ts = [], T
    for n in range(160):
        ts += rnd.choice((0.05, 0.4, 3.0))
        spread = 1 + n // 20
        out.append(
            util.event(
                device=f"10.0.0.{rnd.randrange(1, 2 + spread)}",
                trap_oid=f"1.3.6.1.4.1.2011.5.{rnd.randrange(1, 4)}.1",
                instance=str(rnd.randrange(6)),
                ts=ts,
            )
        )
    return out


async def _rows(store: Store) -> dict[str, list[dict[str, Any]]]:
    return {
        name: [dict(row) for row in await (await store.conn.execute(sql)).fetchall()]
        for name, sql in WRITTEN.items()
    }


@pytest.mark.parametrize("seed", range(3))
async def test_a_batch_leaves_what_a_write_per_trap_would(
    new_database: Callable[[], str], seed: int
) -> None:
    stream = _stream(random.Random(seed))

    async def left(size: int) -> dict[str, list[dict[str, Any]]]:
        store = Store(new_database())
        await store.open()
        engine = Engine(store, asyncio.Queue())
        await engine.start()
        for at in range(0, len(stream), size):
            assert await engine._commit_batch(list(stream[at : at + size]))
        rows = await _rows(store)
        await store.close()
        return rows

    each, once = await left(1), await left(len(stream))
    for name in WRITTEN:
        assert once[name] == each[name], name
    assert "merged" in {r["resolution"] for r in each["situation"]}, "nothing was put to the test"
    assert each["link"] and all(r["root_alarm_id"] for r in each["situation"])


async def test_a_batch_rolled_back_leaves_nothing_for_the_next(store: Store) -> None:
    engine = Engine(store, asyncio.Queue())
    await engine.start()
    async with store.lock:
        for one in _stream(random.Random(1))[:20]:
            await engine._process(one)
        await store.rollback()
        engine.upkeep.discard()
        await engine.upkeep.flush(store)  # would name situations and alarms that do not exist
        await store.commit()
    assert all(not rows for rows in (await _rows(store)).values())

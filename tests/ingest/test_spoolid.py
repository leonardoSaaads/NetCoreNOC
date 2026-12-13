"""Which spool a cursor belongs to (ADR #542, `engine/operate/spoolid.py`).

The cursor was one ``meta`` row for whatever spool the appliance had. Two spools on one schema — a
data volume recreated empty, or a second pod taking over on Kubernetes — then read each other's
cursor, and every trap below it was skipped as classified already. Each spool now has an identity
and a cursor of its own.
"""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

from netcorenoc.engine.operate import spoolid
from netcorenoc.engine.operate.intake import SpoolFeed
from netcorenoc.ingest import records, spool
from netcorenoc.ingest.receiver import QueueItem
from netcorenoc.store import Store

import util


def _write(directory: Path, count: int) -> int:
    writer = spool.SpoolWriter(directory, 1 << 40)
    try:
        events = [util.event(device=f"10.9.0.{i}", ts=time.time()) for i in range(count)]
        return writer.append([records.encode(e) for e in events])
    finally:
        writer.close()


def test_a_spool_keeps_the_identity_it_was_given(tmp_path: Path) -> None:
    directory = tmp_path / "spool"
    first = spoolid.identity(directory)
    assert len(first) == 32 and int(first, 16) >= 0
    assert spoolid.identity(directory) == first, "read back, not made again"
    assert spoolid.identity(tmp_path / "other") != first
    assert (directory / spoolid.ID_FILE).stat().st_mode & 0o777 == 0o600


def test_a_damaged_identity_file_is_replaced_not_trusted(tmp_path: Path) -> None:
    directory = tmp_path / "spool"
    directory.mkdir()
    (directory / spoolid.ID_FILE).write_text("../../etc/passwd\n")
    made = spoolid.identity(directory)
    assert made != "../../etc/passwd" and len(made) == 32


async def test_a_second_spool_on_the_same_schema_reads_from_its_first_record(
    store: Store, tmp_path: Path
) -> None:
    """The Kubernetes case: pod 0 classified 500 records and committed its cursor; pod 1 takes over
    with a spool of 20. Before ADR #542 pod 1 resumed after record 500 and skipped all 20."""
    queue: asyncio.Queue[QueueItem] = asyncio.Queue()
    first = tmp_path / "pod-0"
    _write(first, 3)
    feed0 = await SpoolFeed.open(first, queue, store)
    async with store.lock:
        await store.set_meta(feed0.key, "500")
        await store.commit()
    second = tmp_path / "pod-1"
    _write(second, 20)
    feed1 = await SpoolFeed.open(second, queue, store)
    assert feed1.key != feed0.key
    assert feed1.cursor == 0, "its own spool, read from the start"
    assert (await SpoolFeed.open(first, queue, store)).cursor == 500, "the first keeps its own"


async def test_the_one_row_cursor_of_an_earlier_release_is_adopted_by_its_own_spool_once(
    store: Store, tmp_path: Path
) -> None:
    directory = tmp_path / "spool"
    _write(directory, 40)
    async with store.lock:
        await store.set_meta(spoolid.LEGACY_KEY, "25")
        await store.commit()
    spool_id, cursor = await spoolid.resume(store, directory)
    assert cursor == 25
    async with store.lock:
        assert await store.get_meta(spoolid.LEGACY_KEY) is None, "no other spool can adopt it"
        assert await store.get_meta(spoolid.cursor_key(spool_id)) == "25"


async def test_a_one_row_cursor_beyond_the_spool_is_another_spools_and_not_adopted(
    store: Store, tmp_path: Path
) -> None:
    """A data volume recreated empty: the new spool holds records 1-10 and the database a cursor of
    9 000. Adopted, every new trap would be skipped; it is left alone and reading starts at 0."""
    directory = tmp_path / "spool"
    _write(directory, 10)
    async with store.lock:
        await store.set_meta(spoolid.LEGACY_KEY, "9000")
        await store.commit()
    _spool_id, cursor = await spoolid.resume(store, directory)
    assert cursor == 0
    async with store.lock:
        assert await store.get_meta(spoolid.LEGACY_KEY) == "9000"
    assert (tmp_path / "empty").mkdir() is None
    _id, cursor = await spoolid.resume(store, tmp_path / "empty")
    assert cursor == 0, "a spool with no segment holds no position"

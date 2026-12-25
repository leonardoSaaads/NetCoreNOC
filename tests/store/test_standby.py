"""Two appliances on one schema: the standby waits, the leader is fenced (ADR #542).

Kubernetes runs two pods of the appliance; the schema's instance lock decides which one leads. A
second appliance used to be refused and exit — a pod in a restart loop, never ready to take over.
With a ``standby`` hook it waits for the lock instead, and a leader that lost the lock while it
was disconnected can no longer write a single statement beside the one that took it.
"""

from __future__ import annotations

import asyncio
import time
from urllib.parse import unquote, urlsplit

import asyncpg
import pytest

from netcorenoc.store import STORAGE_ERRORS, Store, StoreRefusedError
from netcorenoc.store.core import lifecycle

import pgtemp


async def _terminate(db_url: str, keep: int | None = None) -> None:
    """Cut the appliance's writer connections on this test's database, all but ``keep``'s: what
    the server sees of a partition. As the server's own role, which may end any session."""
    database = unquote(urlsplit(db_url).path.lstrip("/"))
    raw = await asyncpg.connect(pgtemp.server())
    try:
        # `pg_terminate_backend(pid, timeout)` waits for the backend to be gone: until it is, it
        # still holds its locks, and a test that went on at once raced the server.
        await raw.execute(
            "SELECT pg_terminate_backend(pid, 5000) FROM pg_stat_activity WHERE datname = $1 "
            "AND application_name = 'netcorenoc' AND pid IS DISTINCT FROM $2::int",
            database,
            keep,
        )
    finally:
        await raw.close()


async def test_a_standby_waits_for_the_lock_and_takes_it_when_the_leader_stops(
    db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = 0

    async def wait() -> None:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.05)

    leader = Store(db_url)
    await leader.open()
    assert leader.led_since is not None
    standby = Store(db_url)
    standby.standby = wait
    opening = asyncio.create_task(standby.open())
    try:
        await asyncio.sleep(0.5)
        assert not opening.done(), "the standby opened beside the leader"
        assert calls >= 3, "the hook runs between two tries"
        assert standby.led_since is None
        await leader.close()
        await asyncio.wait_for(opening, timeout=10)
        assert standby.led_since is not None and not standby.instance_lost
        async with standby.lock:
            await standby.set_meta("probe", "1")  # it writes: the schema is its own now
            await standby.commit()
    finally:
        opening.cancel()
        await leader.close()
        await standby.close()


async def test_a_standby_does_not_take_the_lock_right_after_its_own_reconnect(
    db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An advisory lock is not replicated: after a database failover the first appliance to reach
    the new primary would win it. The grace after a reconnect leaves it to the leader."""
    monkeypatch.setattr(lifecycle, "STANDBY_GRACE_S", 1.5)
    monkeypatch.setattr(lifecycle, "STANDBY_RETRY_S", 0.05)

    async def wait() -> None:
        await asyncio.sleep(0.05)

    leader = Store(db_url)
    await leader.open()
    kept = await leader._db.writer_raw().fetchval("SELECT pg_backend_pid()")
    standby = Store(db_url)
    standby.standby = wait
    opening = asyncio.create_task(standby.open())
    try:
        await asyncio.sleep(0.3)
        await _terminate(db_url, keep=kept)  # the standby's connection: the leader keeps its own
        async with asyncio.timeout(10):
            while standby.reconnects < 1:  # it noticed, and has a new connection
                await asyncio.sleep(0.02)
        cut = time.monotonic()
        await leader.close()  # the lock is free now
        await asyncio.wait_for(opening, timeout=10)
        assert time.monotonic() - cut >= 1.0, "taken inside the grace after a reconnect"
        assert standby.reconnects >= 1
    finally:
        opening.cancel()
        await leader.close()
        await standby.close()


class _Hook:
    """A standby hook that knows whether the leader is gone (`Standby.leader_gone`)."""

    def __init__(self, gone: bool) -> None:
        self.gone, self.asked = gone, 0

    async def __call__(self) -> None:
        await asyncio.sleep(0.05)

    async def leader_gone(self) -> bool:
        self.asked += 1
        return self.gone


@pytest.mark.parametrize("gone", [True, False])
async def test_a_leader_gone_with_its_node_ends_the_grace_after_a_reconnect(
    db_url: str, monkeypatch: pytest.MonkeyPatch, gone: bool
) -> None:
    """ADR #555, the two-node drill: the leader's node and the database's primary were lost
    together; the replica was promoted, and the standby left the lock to nobody for 30 s — traps
    lost all the while. A hook that knows the leader's pod is not Ready ends the grace; one that
    does not keep it."""
    monkeypatch.setattr(lifecycle, "STANDBY_GRACE_S", 3.0)
    monkeypatch.setattr(lifecycle, "STANDBY_RETRY_S", 0.05)
    leader = Store(db_url)
    await leader.open()
    kept = await leader._db.writer_raw().fetchval("SELECT pg_backend_pid()")
    standby = Store(db_url)
    hook = _Hook(gone)
    standby.standby = hook
    opening = asyncio.create_task(standby.open())
    try:
        await asyncio.sleep(0.3)
        assert hook.asked == 0, "asked only during a grace: no API call while it simply waits"
        await _terminate(db_url, keep=kept)
        async with asyncio.timeout(10):
            while standby.reconnects < 1:
                await asyncio.sleep(0.02)
        cut = time.monotonic()
        await leader.close()
        await asyncio.wait_for(opening, timeout=10)
        took = time.monotonic() - cut
        assert hook.asked >= 1
        if gone:
            assert took < 1.5, f"waited {took:.1f}s for a leader that was gone"
        else:
            assert took >= 2.0, "a leader that may come back keeps its grace"
    finally:
        opening.cancel()
        await leader.close()
        await standby.close()


async def test_a_leader_that_lost_the_lock_is_fenced_not_reconnected_beside_it(
    db_url: str,
) -> None:
    """The old leader's connection went; another appliance took the lock meanwhile. Its rollback
    reconnects, is refused the lock — and leaves the connection cut: before, the next rollback found
    it open, rolled back, and the writer carried on writing beside the new leader."""
    old = Store(db_url)
    await old.open()
    await _terminate(db_url)
    new = Store(db_url)
    await new.open()  # the server freed the lock with the old session
    try:
        for _ in range(2):  # and every later attempt is refused the same way
            with pytest.raises(StoreRefusedError, match="lost schema"):
                async with old.lock:
                    await old.rollback()
            assert old.instance_lost
            assert old._db.writer_raw().is_closed(), "the unlocked connection was kept"
        with pytest.raises((asyncpg.InterfaceError, asyncpg.PostgresConnectionError)):
            await old.conn.execute("UPDATE meta SET value = value WHERE key = 'x'")
    finally:
        await old.close()  # terminated, not committed or waited for
        await new.close()


async def test_a_writer_the_server_ended_is_a_storage_error_every_time(
    store: Store, db_url: str
) -> None:
    """A switchover ends every connection. asyncpg 0.32 then raises, for the statement it is
    sending, one of three errors — now and then ``InternalClientError``, which was not a storage
    error: the engine's supervisor took it for a defect and the spool set aside the trap in flight.
    Each must be retried on a new connection, which the rollback opens. Fails without the fix."""
    seen: dict[str, int] = {}

    async def busy() -> None:  # statements with parameters, back to back, as an engine's batch
        while True:
            async with store.lock:
                await store.get_meta("probe")
                await store.commit()
            await asyncio.sleep(0.005)

    for _ in range(24):
        running = asyncio.create_task(busy())
        await asyncio.sleep(0.05)
        await _terminate(db_url)
        async with asyncio.timeout(5):
            try:
                await running
            except STORAGE_ERRORS as exc:  # anything else fails the test, as it stopped the engine
                seen[type(exc).__name__] = seen.get(type(exc).__name__, 0) + 1
        async with store.lock:
            await store.rollback()  # a new connection; the instance lock again
            await store.set_meta("probe", "1")
            await store.commit()
    assert sum(seen.values()) == 24, seen
    assert not store.instance_lost and store.reconnects >= 1


async def test_a_leader_whose_session_falls_silent_loses_the_lock_to_its_standby(
    db_url: str,
) -> None:
    """A node that froze (the lab's `docker pause`) keeps its kernel answering TCP keepalives, so
    the server never saw its leader go and the standby waited for good. With ``fence_s`` the
    server ends a writer silent that long, and the lock goes with it. Readers and the CLI's
    non-exclusive stores are never fenced: an idle pool connection is no hung leader."""
    leader = Store(db_url, fence_s=1.0)
    await leader.open()
    standby = Store(db_url, fence_s=1.0)

    async def wait() -> None:
        await asyncio.sleep(0.05)

    standby.standby = wait
    tool = Store(db_url, exclusive=False, create=False, fence_s=1.0)
    await tool.open()
    try:
        raw = leader._db.writer_raw()
        assert await raw.fetchval("SHOW idle_session_timeout") == "1s"
        assert await raw.fetchval("SHOW idle_in_transaction_session_timeout") == "1s"
        assert await tool._db.writer_raw().fetchval("SHOW idle_session_timeout") == "0"
        async with leader.reading():
            reader = leader._db.current().raw
            assert await reader.fetchval("SHOW idle_session_timeout") == "0"
        started = time.monotonic()
        await asyncio.wait_for(standby.open(), timeout=15)  # the leader froze: it says nothing
        assert standby.led_since is not None and time.monotonic() - started < 10
        with pytest.raises(STORAGE_ERRORS):  # what the leader finds once it thaws
            await raw.fetchval("SELECT 1")
    finally:
        await tool.close()
        await standby.close()
        await leader.close()


async def test_without_a_hook_a_held_lock_is_still_refused_by_name(db_url: str) -> None:
    first = Store(db_url)
    await first.open()
    try:
        second = Store(db_url)
        with pytest.raises(StoreRefusedError, match="NETCORENOC_STANDBY=1"):
            await second.open()
    finally:
        await first.close()


async def test_records_handed_over_are_queued_once_and_forgotten_by_spool(store: Store) -> None:
    async with store.lock:
        spool = "a" * 32
        assert await store.hand_over(spool, [(1, b"one"), (2, b"two")], "pod-1") == 2
        assert await store.hand_over(spool, [(2, b"two"), (3, b"three")], "pod-1") == 1
        await store.hand_over("b" * 32, [(7, b"seven")], "pod-0")
        await store.commit()
        rows = await store.handed_over(10)
        assert [(s[:1], q) for s, q, _ in rows] == [("a", 1), ("a", 2), ("a", 3), ("b", 7)]
        await store.forget_handed(spool, 2)
        await store.commit()
        assert await store.handoff_waiting() == 2
        assert [q for _, q, _ in await store.handed_over(10)] == [3, 7]


async def test_instances_report_and_only_the_lock_holder_stays_leader(store: Store) -> None:
    async with store.lock:
        await store.report_instance("netcorenoc-0", "leader", 1000.0, "0.30.0")
        await store.report_instance("netcorenoc-1", "standby", 2000.0, "0.30.0")
        await store.commit()
        # netcorenoc-1 took over: the old leader's row is not a second leader
        await store.report_instance("netcorenoc-1", "leader", 3000.0, "0.30.0")
        await store.forget_instances(3600.0, "netcorenoc-1")
        await store.commit()
        rows = await store.instances()
    assert [(r["name"], r["role"]) for r in rows] == [("netcorenoc-1", "leader")]
    assert rows[0]["since"] == 3000.0 and rows[0]["seen_s"] < 60


async def test_takeover_ends_what_the_previous_leader_left_running(store: Store) -> None:
    now = time.time()
    async with store.lock:
        inside = await store.noc_create_agent(
            {"name": "Atlas", "role": "engineer", "adapter": "claude", "entry": True}, now, "t"
        )
        outside = await store.noc_create_agent(
            {"name": "Nova", "role": "engineer", "adapter": "webhook", "entry": True}, now, "t"
        )
        runs = []
        for agent in (inside, outside):
            run = await store.noc_wake(agent, "on_demand", None, "t", now)
            await store.noc_agent_run_start(run, now)
            runs.append(run)
        search = await store.open_search_run(by="t", seed=1, budget={}, at=now)
        await store.commit()
        assert await store.end_interrupted(now + 1) == (
            [{"id": runs[0], "agent_id": inside, "situation_id": None}],
            1,
        ), "the runs it ended, for the caller to resume (ADR #543)"
        await store.commit()
        assert await store.end_interrupted(now + 2) == ([], 0), "once"
        ended, kept = [await store.noc_agent_run(r) for r in runs]
        agents = {int(a["id"]): a for a in await store.noc_agents()}
        searches = await store.search_runs(10)
    assert ended is not None and ended["status"] == "failed" and "interrupted" in ended["error"]
    assert kept is not None and kept["status"] == "running", "a webhook agent drives its own run"
    assert agents[inside]["status"] == "idle" and agents[outside]["status"] == "running"
    assert next(s for s in searches if s["id"] == search)["status"] == "failed"

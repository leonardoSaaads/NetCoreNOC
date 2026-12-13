"""A raise and its clear, taken in the order they happened — not the order they arrived (ADR #542).

Traps reach the engine out of order: a proxy's spool drained after its link came back, a standby's
spool handed to the leader after a Kubernetes failover, a batch replayed after a database failover.
Before ADR #542 the alarm table took whatever came last: a raise older than its clear reopened the
alarm (an incident for a fault already over), and a clear older than a newer raise closed a fault
still on (the NOC told it was fine). Both are now decided by the time each trap arrived.
"""

from __future__ import annotations

from netcorenoc.store import Store

import util


async def _status(store: Store, alarm_id: int) -> tuple[str, float, int]:
    cur = await store.conn.execute(
        "SELECT status, last_seen, count FROM alarm WHERE id = ?", (alarm_id,)
    )
    row = await cur.fetchone()
    assert row is not None
    return str(row["status"]), float(row["last_seen"]), int(row["count"])


async def test_a_raise_older_than_its_clear_does_not_reopen_the_alarm(store: Store) -> None:
    async with store.lock:
        raised = await store.ingest(util.event(ts=1000.0))
        assert raised.activated
        cleared = await store.clear_alarm(raised.device_id, raised.class_id, "", 1100.0)
        assert cleared == raised.alarm_id
        late = await store.ingest(util.event(ts=1050.0))  # sent before the clear, arrived after
        assert not late.activated and late.previous_seen == 1100.0
        assert await _status(store, raised.alarm_id) == ("cleared", 1100.0, 2)
        again = await store.ingest(util.event(ts=1200.0))  # a real re-raise, after the clear
        assert again.activated
        assert await _status(store, raised.alarm_id) == ("active", 1200.0, 3)
        await store.commit()


async def test_a_clear_older_than_the_last_raise_does_not_close_the_fault(store: Store) -> None:
    async with store.lock:
        raised = await store.ingest(util.event(ts=1000.0))
        await store.ingest(util.event(ts=1300.0))  # the fault is still being reported at 1300
        stale = await store.clear_alarm(raised.device_id, raised.class_id, "", 1200.0)
        assert stale is None, "the clear describes an earlier spell of the fault"
        assert await _status(store, raised.alarm_id) == ("active", 1300.0, 2)
        fresh = await store.clear_alarm(raised.device_id, raised.class_id, "", 1400.0)
        assert fresh == raised.alarm_id
        assert (await _status(store, raised.alarm_id))[0] == "cleared"
        await store.commit()


async def test_a_late_repeat_counts_but_never_moves_last_seen_back(store: Store) -> None:
    async with store.lock:
        raised = await store.ingest(util.event(ts=2000.0))
        await store.ingest(util.event(ts=2100.0))
        late = await store.ingest(util.event(ts=2050.0))
        assert not late.activated and late.count == 3
        assert await _status(store, raised.alarm_id) == ("active", 2100.0, 3)
        await store.commit()


async def test_a_hand_clear_is_never_compared_with_a_trap_s_clock(store: Store) -> None:
    """A hand-clear is stamped by the appliance's clock; a trap by the receiver's, which may be a
    proxy's running behind. A raise newer than the last trap reopens the alarm, whatever the time
    of the hand-clear: a skewed clock must never swallow a real fault."""
    async with store.lock:
        raised = await store.ingest(util.event(ts=3000.0))
        assert await store.manual_clear_alarm(raised.alarm_id, 9_000.0)  # the appliance's clock
        again = await store.ingest(util.event(ts=3100.0))  # the proxy's clock, behind
        assert again.activated, "a real raise after a hand-clear was swallowed"
        assert await _status(store, raised.alarm_id) == ("active", 3100.0, 2)
        await store.commit()


async def _early(store: Store) -> list[tuple[str, float]]:
    cur = await store.conn.execute("SELECT instance, cleared_at FROM alarm_early_clear")
    return [(str(r["instance"]), float(r["cleared_at"])) for r in await cur.fetchall()]


async def test_a_clear_that_came_before_the_first_raise_leaves_that_raise_cleared(
    store: Store,
) -> None:
    """Measured on the lab's cluster: a raise spooled by the leader that was stopping, its clear
    received by the successor — the clear found no alarm, and the raise, handed over later, opened
    one that nothing closed (five per hand-over). The clear is kept until its raise comes."""
    async with store.lock:
        device = await store.ne_id("10.0.0.1", 900.0, 1)
        klass = await store.class_id(util.CIENA_TRAP, 900.0)
        assert await store.clear_alarm(device, klass, "1", 1100.0) is None
        assert await store.clear_alarm(device, klass, "1", 1090.0) is None  # the newest is kept
        assert await _early(store) == [("1", 1100.0)]
        late = await store.ingest(util.event(instance="1", ts=1050.0))
        assert late.stale and not late.activated, "an incident for a fault already over"
        assert await _status(store, late.alarm_id) == ("cleared", 1100.0, 1)
        assert await _early(store) == [], "the alarm carries it from now on"
        again = await store.ingest(util.event(instance="1", ts=1200.0))
        assert again.activated and not again.stale
        # A clear older than the raise that comes next ended an earlier spell: the raise opens.
        assert await store.clear_alarm(device, klass, "2", 1300.0) is None
        fresh = await store.ingest(util.event(instance="2", ts=1400.0))
        assert fresh.activated and await _status(store, fresh.alarm_id) == ("active", 1400.0, 1)
        # The retired clear class (engine `_handle_clear`) keeps nothing.
        assert await store.clear_alarm(device, klass, "3", 1500.0, keep=False) is None
        assert await _early(store) == []
        await store.commit()


async def test_a_clear_that_came_before_a_re_raise_keeps_the_alarm_cleared(store: Store) -> None:
    async with store.lock:
        raised = await store.ingest(util.event(ts=1000.0))
        await store.clear_alarm(raised.device_id, raised.class_id, "", 1100.0)
        # The next spell: its clear by one path, then its raise by the other.
        assert await store.clear_alarm(raised.device_id, raised.class_id, "", 1300.0) is None
        late = await store.ingest(util.event(ts=1250.0))
        assert late.stale and not late.activated
        assert await _status(store, raised.alarm_id) == ("cleared", 1300.0, 2)
        assert await _early(store) == [], "a key with an alarm keeps it on the alarm"
        await store.commit()


async def test_a_kept_clear_is_pruned_with_the_cleared_alarms(store: Store) -> None:
    async with store.lock:
        device = await store.ne_id("10.0.0.9", 100.0, 1)
        klass = await store.class_id(util.CIENA_TRAP, 100.0)
        await store.clear_alarm(device, klass, "old", 100.0)
        await store.clear_alarm(device, klass, "new", 9_000.0)
        await store.prune(10_000.0, 5_000.0)
        assert [i for i, _ in await _early(store)] == ["new"]
        await store.commit()

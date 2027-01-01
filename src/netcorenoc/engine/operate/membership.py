"""Keeping the engine's in-memory membership honest when an **operator** moves rows.

`Engine` holds two maps that mirror `situation_alarm` — `sit_of` (alarm -> its open situation) and
`members` (situation -> its `Member` list) — and they exist so the correlator's hot path never has
to read them back. Every writer of those maps has been the ingest path itself, so they could not
disagree with the database: the same function wrote both.

This release adds four writers that are **not** the ingest path, and this module is the whole of
their in-memory half. It is deliberately small, deliberately dumb, and it decides nothing.

**Why here rather than in `engine.py`.** `engine/operate/engine.py` is byte-identical through this
release (DECISIONS #259) — `TRAP_PATH_HASHES` and `TRAP_PATH_BODY_HASHES` are unchanged, and that
is the strongest available evidence that a release which adds a state machine, an event log and five
operator operations did not touch the trap path. Adding a mixin would have changed its class header
and forfeited exactly that. These are free functions taking the engine, the way
`engine/dataset/labels.py` takes the store and the capture.

**What happens if a map is wrong.** Nothing catastrophic and nothing silent: `sit_of` decides which
situation a *newly linked* alarm joins, so a stale entry would merge into a situation the alarm has
left. The functions below are called inside the same `write_txn` as the row movement, so the two
land together or not at all.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from netcorenoc.engine.correlate.rootcause import Member

if TYPE_CHECKING:  # pragma: no cover - type-only, no runtime edge (tests/repo/test_layers.py)
    from netcorenoc.engine.operate.engine import Engine

__all__ = ["cleared", "merged", "moved", "reload", "reroot", "split"]


async def reload(engine: Engine) -> None:
    """The two maps as the database has them: at start, and after **any** rolled-back batch.

    ADR #450. A batch the store rolled back had already been applied to memory as it went — an
    alarm mapped to the situation it joined, a situation created, a merge folded — and none of it
    is in the database any more. Kept, the next attempt at the same traps found each alarm "already
    a member" and wrote no membership row: measured, one alarm of a 509-alarm storm left out of
    its situation after a single storage error. So the maps are read back, and the correlator
    forgets every alarm the rollback removed (ids above the highest one that exists — a sequence
    never hands a rolled-back id out again, so those are exactly the rolled-back ones) and every
    situation that is not live. A capture run the rollback took with it is re-opened, or every pair
    row after it would name a run that does not exist (ADR #452). The caller holds the store lock.

    ADR #540: ``memory_stale`` is true from here until every read is done. A database lost in a
    failover can stop it half way, maps emptied; the engine then reads them again before it
    classifies anything else, rather than treat every alarm as in no situation.
    """
    engine.memory_stale = True
    engine.sit_of.clear()
    engine.members.clear()
    for row in await engine.store.open_situation_members():
        sid = int(row["situation_id"])
        member = Member(
            int(row["alarm_id"]),
            int(row["class_id"]),
            int(row["device_id"]),
            float(row["first_seen"]),
        )
        engine.members.setdefault(sid, []).append(member)
        engine.sit_of[member.alarm_id] = sid
    newest = await engine.store.newest_alarm_id()
    for lane in engine.lanes:  # ADR #495: every broker's correlator forgets what rolled back
        correlator = lane.correlator
        for alarm_id in [a for a in {*correlator.index, *correlator.live} if a > newest]:
            correlator.remove(alarm_id)
        correlator.grouper.prune(set(engine.members))
    engine.upkeep.discard()
    engine.upkeep.retain(())  # every root sample is rebuilt from the members just read
    run_id = engine.capture.run_id
    if run_id is not None:
        current = await engine.store.latest_capture_run()
        if current is None or int(current["id"]) != run_id:
            engine.capture.run_id = None  # so `open_run` cannot mistake the lost run for current
            await engine._capture_run(time.time())
    engine.memory_stale = False


def moved(engine: Engine, alarm_id: int, from_situation: int, to_situation: int) -> None:
    """One alarm changes situation. The `Member` record travels with it, unchanged.

    The record itself is not rebuilt from the database: it carries the alarm's class, device and
    first-seen time, none of which a move changes, and rebuilding it would be a second read of facts
    the map already holds correctly.

    A destination the engine is not tracking — a `resolved` situation the operator moved into, which
    the route refuses, or one that resolved between the read and the write — simply gains no
    in-memory entry. `sit_of` then does not name it, which is the correct state for a situation the
    correlator is no longer growing.
    """
    member = next(
        (m for m in engine.members.get(from_situation, []) if m.alarm_id == alarm_id), None
    )
    if member is not None:
        engine.members[from_situation].remove(member)
    if to_situation in engine.members and member is not None:
        engine.members[to_situation].append(member)
        engine.sit_of[alarm_id] = to_situation
    else:
        engine.sit_of.pop(alarm_id, None)


def merged(engine: Engine, dst: int, src: int) -> None:
    """`src`'s members become `dst`'s. **The same bookkeeping `_assign_situation` does on a merge**,
    which is why it is written the same way: pop the source, re-point each member, append."""
    for member in engine.members.pop(src, []):
        engine.sit_of[member.alarm_id] = dst
        engine.members.setdefault(dst, []).append(member)


def split(engine: Engine, situation_id: int, new_situation: int, departing: set[int]) -> None:
    """`departing` leaves `situation_id` for `new_situation`, which the engine starts tracking.

    The new situation is live, so it gets a `members` entry: the correlator may legitimately grow
    it, and a situation the engine does not track would silently stop accepting new members.
    """
    staying = [m for m in engine.members.get(situation_id, []) if m.alarm_id not in departing]
    leaving = [m for m in engine.members.get(situation_id, []) if m.alarm_id in departing]
    if situation_id in engine.members:
        engine.members[situation_id] = staying
    engine.members[new_situation] = leaving
    for member in leaving:
        engine.sit_of[member.alarm_id] = new_situation


async def reroot(engine: Engine, *situations: int) -> None:
    """The probable root of each, picked again from the members it has now, by the rule an arriving
    alarm uses. Until v0.34.1 the root stayed the one it was: a merge kept the destination's own
    when the other's explained both, and a split or a move could leave it on an alarm that had gone.
    The caller holds the transaction of the rows it moved."""
    brokers = await engine.store.situation_brokers(list(situations))
    rows: list[tuple[int | None, int]] = []
    for sid in situations:
        members = engine.members.get(sid)
        if members and sid in brokers:
            precedence = engine.lanes.of(brokers[sid]).precedence
            rows.append((precedence.pick_root(members, engine.upkeep.earliest(sid, members)), sid))
    await engine.store.set_roots(rows)


def cleared(engine: Engine, alarm_id: int) -> None:
    """A hand-cleared alarm leaves the correlator's window.

    **The same call `_handle_clear` makes** when a device sends the clear itself:
    `correlator.remove` is O(1) and leaves a tombstone, so an alarm an operator cleared and one the
    network cleared are in the same state afterwards. That is what stops a zombie clear from
    being a second kind of cleared alarm nothing else knows about.

    `sit_of` and `members` are deliberately **not** touched: the alarm is still a member of its
    situation, and a cleared member is an ordinary thing for a situation to hold — `all_cleared` is
    the query that asks whether every one of them is.
    """
    engine.lanes.remove(alarm_id)

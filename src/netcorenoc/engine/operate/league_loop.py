"""The slow loop's judge step: re-rank the league on this site's labels and record the champion.

ADR #495: **per broker**. Each broker's lane is judged on the labels its own situations produced,
and its decision is its own `league_decision` row; a broker with too few labels keeps the offline
order, exactly as a new appliance does.

v0.27.0 (ADR #423). The appliance runs two loops, after OpenRAN's split between the near-real-time
and the non-real-time RAN Intelligent Controllers (O-RAN.WG2, *Non-RT RIC Architecture*; O-RAN.WG3,
*Near-RT RIC Architecture*):

* the **fast loop** is the engine's batch: per activation, the champion scores the candidate pairs,
  grouping places the alarm, the lifecycle guard keeps confirmed work confirmed
  (`proposals.route`), and every challenger scores a sample in shadow (`LeagueShadow`). Bounded
  work, no I/O beyond the batch's own transaction, and it never judges;
* the **slow loop** is this step, on the maintenance cadence every :data:`JUDGE_EVERY_TICKS`
  ticks: it reads every label the site has produced, lets `league_judge.choose` re-rank the
  members on them, and — when the champion changes — writes a `league_decision` and an audit
  row. The fast loop picks the decision up at its next reload point, never mid-batch.

The interface between the two is one table row, which is what makes the slow loop's work
reviewable after the fact and keeps the fast loop's cost independent of how much the slow loop
thinks.

**Lock discipline.** The labels are read under `store.lock`; the judging — every member's log loss
on every labelled pair, which is the only expensive part — runs in a worker thread with the lock
released; the decision is written under the lock in its own transaction. A failure anywhere is
logged and rolled back, and the champion stays what it was.

**Only when something changed** (ADR #558). The judgement is a function of the labels, the members,
the champion, the pin and which members are over the latency budget; when none of them changed
since the last pass, the last view stands and nothing is recomputed. The lab measured why: 24 000
labelled pairs took `choose` 21 s on the leader's 500m of CPU, every five minutes, and the
receiver, sharing that CPU, fell 25 s behind each time.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from typing import TYPE_CHECKING, Any

from netcorenoc.crosscutting.auditing import audit
from netcorenoc.engine.model import league_judge, site, site_labels

if TYPE_CHECKING:  # pragma: no cover - type-only, no runtime edge (tests/repo/test_layers.py)
    from netcorenoc.engine.operate.engine import Engine
    from netcorenoc.engine.operate.lanes import Lane

__all__ = ["JUDGE_EVERY_TICKS", "judge_step"]

log = logging.getLogger("netcorenoc")

JUDGE_EVERY_TICKS = 60  # five minutes at the 5 s maintenance cadence


async def judge_step(engine: Engine, now: float) -> dict[str, Any] | None:
    """One pass of the judge **for every broker** (ADR #495). Returns the Default broker's view
    (also kept on each lane's ``league_view``)."""
    out: dict[str, Any] | None = None
    for lane in engine.lanes:
        view = await _judge(engine, lane, now)
        if lane is engine.lanes.default:
            out = view
    return out


async def _judge(engine: Engine, lane: Lane, now: float) -> dict[str, Any] | None:
    """One broker's judge: its league re-ranked on its own labels, its decision recorded."""
    members = lane.league_members
    if members is None or not members.members:
        return None
    store, broker = engine.store, lane.broker_id
    async with store.lock:
        pairs = await site_labels.label_pairs(store, broker)
        latest = await store.latest_league_decision(broker)
        pinned = await store.decider_pin(broker)
        current = None if latest is None else str(latest["champion"])
        key = _inputs(pairs, members, current, pinned, engine.latency_us)
        if key == lane.league_key and lane.league_view is not None:
            return lane.league_view  # nothing it judges on changed: the same choice, unrecomputed
        features = await store.pair_features([int(p["pair_id"]) for p in pairs])
    rows = await asyncio.to_thread(site.rows_from, pairs, features)
    choice = await asyncio.to_thread(
        league_judge.choose,
        members,
        rows=rows,
        current=current,
        pinned=pinned,
        latency_us=dict(engine.latency_us),
    )
    if choice is None:
        return None
    view: dict[str, Any] = {
        "at": now,
        **choice.as_dict(),
        "labels": {
            "pairs": len(rows),
            "incidents": len({r.incident for r in rows}),
            "negative_bags": len({r.bag for r in rows if r.y == 0}),
        },
        "pinned": pinned,
        "broker": broker,
    }
    # Keyed on the champion this pass leaves recorded: the next pass reads it back as `current`.
    lane.league_view = view
    lane.league_key = _inputs(pairs, members, choice.champion, pinned, engine.latency_us)
    unchanged = (
        latest is not None
        and str(latest["champion"]) == choice.champion
        and bool(latest["pinned"]) == (pinned is not None)
    )
    if unchanged:
        return view
    async with store.lock:
        try:
            await store.add_league_decision(
                at=now,
                champion=choice.champion,
                previous=current,
                actor="judge",
                reason=choice.reason,
                pinned=pinned is not None,
                evidence={
                    "table": choice.table,
                    "comparisons": choice.comparisons,
                    "ineligible": choice.ineligible,
                    "labels": view["labels"],
                },
                broker_id=broker,
            )
            await audit.write_event(
                store,
                ts=now,
                actor="judge",
                role=None,
                source_ip=None,
                action="league.decide",
                outcome="ok",
                object_type="league",
                object_id=choice.champion,
                details={
                    "previous": current,
                    "reason": choice.reason,
                    "pinned": pinned,
                    "broker": broker,
                },
            )
            await store.commit()
        except Exception:
            await store.rollback()
            log.exception("the league judge could not record its decision; the champion stays")
            return None
    return view


def _inputs(
    pairs: list[dict[str, Any]],
    members: Any,
    current: str | None,
    pinned: str | None,
    latency_us: dict[str, float],
) -> str:
    """What a judgement depends on, as one digest: the labels (each pair, its verdict, its time and
    the operator's confidence), the members, the champion, the pin and which members are over the
    latency budget. The same digest is the same choice: `league_judge.choose` is deterministic."""
    labels = sorted(
        (
            int(p["pair_id"]),
            str(p.get("verdict")),
            str(p.get("source", "feedback")),
            float(p.get("label_at") or 0.0),
            str(p.get("confidence")),
        )
        for p in pairs
    )
    over = sorted(ref for ref, us in latency_us.items() if us > league_judge.LATENCY_BUDGET_US)
    refs = [m.ref for m in members.members]
    document = json.dumps([labels, refs, current, pinned, over], separators=(",", ":"))
    return hashlib.sha256(document.encode()).hexdigest()

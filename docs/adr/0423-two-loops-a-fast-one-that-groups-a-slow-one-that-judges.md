# 423. Two loops: a fast one that groups, a slow one that judges

Release: v0.27.0

- **Context**: the maintainer asked for the architecture of OpenRAN's RAN Intelligent Controllers —
  a near-real-time loop and a non-real-time loop — with models competing, and for the process to be
  visible. Until now one decider ran, chosen by an admin, and nothing measured the others live.
- **Decision**: the appliance runs **two loops with one table row between them**.
  - **Fast loop** (the engine's batch, per activation): the **champion** scores the candidate
    pairs, grouping places the alarm, the lifecycle guard keeps confirmed work confirmed (#428),
    and every **challenger** scores a bounded sample of the same pairs in shadow
    (`engine/evaluation/league_shadow.py`: at most 12 pairs per activation, one activation in
    eight during a storm). No I/O beyond the batch's transaction; it never judges.
  - **Slow loop** (the maintenance cadence, every 60 ticks ≈ 5 minutes, and on the first tick):
    reads every label the site has produced, lets the judge re-rank the league (#425) in a worker
    thread with the store lock released, and when the champion changes writes an append-only
    `league_decision` row and a `league.decide` audit row. The fast loop picks the decision up at
    its reload point, never mid-batch.
- **Why one row**: the slow loop's cost is then independent of the fast loop's, and its reasoning is
  reviewable after the fact — the row carries the ranking, the latencies and the paired comparisons
  it was taken on.
- **Shadow agreement is observability, not evidence**: how often a challenger agrees with the
  champion says nothing about which is right. It is shown on the Judge screen and read by nothing
  that decides (the rule `CorrelationMonitor` has kept since v0.18.0).
- **Controls**: `tests/test_league.py::test_the_slow_loop_records_the_champion_and_the_fast_loop_runs_it`;
  `tests/test_architecture.py::test_the_engine_holds_no_proposal_or_league_logic` pays for the
  engine's six added lines (599 → 605).

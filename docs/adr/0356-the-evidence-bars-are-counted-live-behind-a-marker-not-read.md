# 356. The evidence bars are counted live, behind a marker, not read off the last training run

Release: v0.19.0

- **The question**: *"I confirmed a grouping — did that do anything?"* The first cut read the
  counts off the newest `challenger_run`, which is written every `TRAIN_EVERY_TICKS` maintenance
  ticks — five minutes. An operator judged a grouping, looked at the bar, and saw it unmoved.
- **The second cut counted live** and cost 1.4 s per read under `store.lock`, which would have put
  a second and a half of ingestion stall behind every operator who opened the console.
- **What ships**: the census is computed by `corpus_stats` — the function `Shadow.train` calls,
  over the same rows, in the same order, so there is still exactly one implementation of the rule
  — and cached against a marker: the row count and highest id of the two tables a judgement
  writes. Two aggregate queries the planner answers from indexes. Measured: **1 410 ms** cold,
  **~3 ms** warm, and a fresh verdict moved `split_bags` from 5 to 6 on the very next read.
- **Not a TTL**, deliberately: a TTL makes the bar lag the click by exactly the interval chosen,
  which is the defect the card exists to disprove.

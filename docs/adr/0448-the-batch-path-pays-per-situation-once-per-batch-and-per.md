# 448. The batch path pays per situation once per batch, and per pair only what it must

Release: v0.31.0

- **Decision**: the situation's derived name is refreshed once per touched situation per batch,
  before the commit (`operate/upkeep.py`), not on every join; the root's earliest-25 sample is kept
  incrementally rather than sorted per activation; an activation's links are one `executemany`
  (`store/batch_writes.py`); `features.vectors` builds an activation's pair vectors in one call,
  making each class- or element-level lookup once; the logistic regression's logit is one fused
  loop; `pick_root` inlines its two probabilities.
- **Exactness is the condition, and it is held**: `make eval` is byte-identical, and so is every
  row of `situation`, `situation_alarm`, `link`, `alarm` and `dataset_pair` on a mixed 6 000-trap
  stream through the old and the new engine. `tests/correlation/test_hot_path_exactness.py` pins
  each rewrite to the definition it replaced. Nothing reads `derived_name` on the batch path, and
  every reader takes `store.lock`, so a name refreshed before the commit is never seen stale.
- **Measured** (4 vCPU sandbox, champion `logistic_regression`): 107-110 -> 180-183 traps/s on an
  activation storm, 269 -> 338 on a mixed stream. `refresh_derived_name` alone had been 2.6 ms of
  every trap's 14.7 ms on a storm, growing with the situation.

# 324. A baseline that cannot be re-cut is a baseline that forbids a corpus

Release: v0.17.0

- **Decision** (decision 6): `make eval-baseline REASON="…"` re-cuts the frozen baseline. It
  **refuses to run without a reason**, checks that before the two-minute replay, and appends the
  digest it replaced beside the digest it wrote — plus every aggregate metric that moved — to
  `eval/baselines/REBASELINE-LOG.md`.
- **Reason**: `make eval`'s stdout hash has held at `c2e8a0ce…` since v0.7.0, which is exactly what a
  large refactor needs: *did this change correlation behaviour when I did not mean to?* It is not a
  reason the corpus may never grow, and before this release the only way to grow it was to overwrite
  `eval/baselines/v0.2.0.json` by hand — an edit no reviewer can distinguish from a behaviour change
  that was papered over. A mandatory reason and a recorded pair of digests turn that into a commit
  someone can argue with.
- **Trade-off accepted**: the log is prose, so it records *a* reason rather than a *true* one. The
  alternative — a machine-checkable justification — would have to know what a legitimate corpus
  change is, which is the judgement the log exists to surface rather than to replace.
- **Measured**: refused three ways (no `REASON`, whitespace `REASON`, no `--reason`); the refusal
  returns in 0.42 s because it precedes the replay, and `tests/test_rebaseline.py` pins that ordering
  by monkeypatching `run_all` to explode. The happy path recorded 8 moved metrics and both digests.
- **Note on the renderer**: the log writes values with `repr`, not the delta table's 4-decimal
  `_fmt`. The v0.2.0 baseline holds `pairwise_f1 = 0.999955` against a current `0.999958` — a real
  move that `_fmt` prints as `1.0000 -> 1.0000`, which would have listed a metric as changed on a
  line showing two identical numbers.

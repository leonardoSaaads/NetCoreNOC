# 327. The corpus is pinned by digest, because the eval hash is not sensitive to it

Release: v0.17.0

- **Decision** (decision 7): `tests/test_eval.py` pins `eval/corpus/` by a path-and-contents digest
  with the scenario count and the total event count beside it. A release that grows the corpus updates
  all three in the same commit, next to the `make eval-baseline REASON="…"` entry that re-cuts the
  baseline (#324).
- **Reason**: `make corpus` regenerates the corpus and `make eval` gates on it, and **nothing
  compared the two**. A regeneration that changed a scenario re-measured the frozen baseline against
  a different subject, and the only symptom was a `make eval` hash that moved for a reason nobody had
  to state. The pin turns that into a red test naming which of the three things changed.
- **What makes it worth having rather than redundant**: measured in Phase 0, `make eval`'s stdout
  hash is **insensitive to a 50 % perturbation of the class-affinity term** — no link on this corpus
  crossed the threshold differently, so no aggregate metric moved. A snapshot of aggregates can only
  see a change that moves an aggregate. A digest over the corpus bytes is insensitive to nothing, and
  the two instruments now fail for different reasons, which is the point of having both.
- **Why the path is in the digest**: `harness.run_all` enumerates the directory with
  `sorted(CORPUS_DIR.glob("*.json"))`, so the **filenames are the replay order**. A digest over
  contents alone would let two scenarios swap names and change the order silently.
- **Trade-off accepted**: three constants to update whenever the corpus legitimately changes. That is
  the reviewable-line-in-a-diff cost `TRAP_PATH_HASHES`, `UI_HASHES` and `SRC_TREE_DIGEST` already
  pay, and the alternative is the invisible edit above.
- **Measured**: 10 scenarios, 3 159 events, digest `85f73f07…`. Injections: one varbind value changed
  inside a scenario, count preserved → red on the digest; a scenario file renamed with bytes
  identical → red on the digest; a scenario added → red on the count. Control green each time.

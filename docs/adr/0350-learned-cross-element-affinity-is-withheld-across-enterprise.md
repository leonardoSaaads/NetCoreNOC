# 350. Learned cross-element affinity is withheld across enterprise subtrees

Release: v0.18.0 · F76

- **The decision**: when two alarms are on different network elements *and* their trap OIDs are in
  different enterprise subtrees (the first seven dot-components), the `entity_affinity` term
  contributes 0. Same-element pairs are untouched — `E` is structural there, not learned — and
  class affinity is never withheld.
- **Why not a threshold, and why not a bridge count**: both were measured and neither works. The
  seven cross-incident links in `dual_incident` scored 0.5857 to 0.7243 against twenty-five
  within-incident links at 0.6161 to 0.7684 — **overlapping**, with one pair either side of the
  boundary at 0.7134 and 0.7131. And the two incidents were joined by **seven** edges, not the one
  weak bridge F76 describes, so no rule about how many links a merge needs would have separated
  them either. Measuring is what found this; the expected fix does not exist.
- **Why this is a prior and not a taxonomy**: `E` claims *"these two elements go together"*, and
  F61 measured that claim to cost six alarms. The subtree relation is independent evidence about
  whether the two alarms are the same kind of thing at all. Leaving class affinity ungated is what
  keeps *"structure emerges from the stream"* true across vendors: a pair that genuinely recurs
  accumulates `A` and links on it.
- **Why now**: `same_oid_root` was registered in `PREREGISTRATION-0.9.0.md` §2.3 in **v0.9.0** and
  went unimplemented for nine releases for one recorded reason — it needed an edit to
  `correlate.py`, whose bytes were pinned. The v0.18.0 brief withdrew that pin by name.
- **Measured, whole corpus**: `dual_incident` `pairwise_f1` 0.6364 → 1.0000, `ari` 0.0000 →
  1.0000, `over_merge_rate` 1.0000 → 0.0000. The other nine scenarios do not move on any metric;
  `under_merge_rate` stays 0.0000 on all ten; corpus `over_merge_rate` 0.0312 → 0.0000. Gating the
  class term as well was measured and changes nothing further, so the narrower gate ships.
- **Declared**: this is a correlation behaviour change. `make eval`'s stdout hash moves
  `c2e8a0ce…` → `c75b42aa…` (the intermediate `ecab6c45…`, before the baseline was re-cut, is recorded here because the printed table carries the baseline's own numbers, so the re-cut moves the hash a second time), the baseline is re-cut with its reason, and
  `tests/test_eval.py::DECLARED_DIVERGENCES` records `dual_incident` as a deliberate departure
  from the v0.2.0 parity baseline with a control asserting it is a real one.
- **The limitation**: no corpus scenario has a ground-truth incident spanning two subtrees on
  different elements, so the corpus cannot price this gate. The nearest measurement — thirty
  recurrences of one genuine cross-vendor pair yielding `entity_affinity 0.0000` and a total of
  0.4652 against a 0.5 threshold — says there is no such capability to lose today. The missing
  scenario is recorded as a gap, not argued away.

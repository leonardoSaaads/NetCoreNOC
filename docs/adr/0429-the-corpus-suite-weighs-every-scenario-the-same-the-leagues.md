# 429. The corpus suite weighs every scenario the same; the league's first training

Release: v0.27.0

- **Context**: #425 ranks members by the mean pairwise F1 over five suites, the fifth being the
  hand-labelled `eval/corpus`, read from each manifest's `corpus.aggregate.pairwise_f1`. That
  aggregate is **pooled over pairs**, and `olt_storm`, `pon_dying_gasp` and `chassis_card_fail`
  hold almost all of them. The first member evaluated (the GAM) split the ten-alarm `fiber_cut`
  (F1 0.60), half-merged both `dual_incident` variants (0.83) and merged every `background_noise`
  alarm (0.00, over-merge 1.00), and still pooled to **1.000**. `make eval`'s gate reads the same
  pooled aggregate (`GATE_METRICS` against `current.json`'s `aggregate`), so it is blind to the
  same scenarios.
- **Decision**: the judge's corpus suite is the **mean of pairwise F1 over the corpus scenarios**,
  each weighing the same (`league_judge.corpus_score`). The Judge screen reads the judge's own suite
  numbers from `/api/judge` (`suites`), so the browser holds no second definition, and draws the
  corpus scenario by scenario.
- **When**: this was changed **after** the GAM's corpus numbers were read and **before** any other
  member's corpus numbers existed (their evaluations were still running). It is a correction of the
  measurement, not a re-choice of the winner; the order it produces is recorded below as it fell.
- **The judge's table** (`make train` at seed 2026 on dataset `34c08fafb036b1be`; documents in
  `engine/model/league/`; scores are pairwise F1, the corpus the mean over its eleven scenarios):

  | # | member | score | iid | concurrency | optical | protocol | corpus | repair/incident | bar |
  |---|---|---|---|---|---|---|---|---|---|
  | 1 | random forest | 0.946 | 0.962 | 0.946 | 0.974 | 0.994 | 0.854 | 0.352 | 68/70 |
  | 2 | logistic regression | 0.947 | 0.963 | 0.924 | 0.973 | 0.964 | 0.909 | 0.360 | 66/70 |
  | 3 | GAM | 0.948 | 0.963 | 0.968 | 0.972 | 0.993 | 0.842 | 0.374 | 64/70 |
  | 4 | boosted trees | 0.917 | 0.961 | 0.946 | 0.976 | 0.993 | 0.709 | 0.335 | 69/70 |
  | 5 | decision tree | 0.902 | 0.965 | 0.986 | 0.977 | 0.992 | 0.593 | 0.357 | 66/70 |

  The first three are within 0.002 of each other — inside `TIE` (0.005) — so #425's tie-break
  decides: the fewest repair gestures per incident on the generated splits. **The random forest is
  the champion on day 0**, and the reason it carries says so (`_why_first`). Every member beats the
  formula on every generated split (on `test_iid` the champion needs 0.344 repair gestures per
  incident against the formula's 0.403, 32 streams, 3 809 incidents), and none clears the whole
  quality bar: the champion misses `test_concurrency`'s repair ratio (0.903 against ≤ 0.90) and the
  held-out `optical_protection` family (1.42× the formula's repair work).
- **The corpus, scenario by scenario** (pairwise F1; the formula is `make eval` at v0.26.0):

  | scenario | formula | RF | LR | GAM | boosted | tree |
  |---|---|---|---|---|---|---|
  | `background_noise` | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
  | `camera_nvr` | 1.000 | 0.713 | 1.000 | 1.000 | 0.713 | 0.615 |
  | `decoy_varbinds` | 1.000 | 1.000 | 1.000 | 1.000 | 0.838 | 0.819 |
  | `dual_incident` | 1.000 | 1.000 | 1.000 | 0.833 | 0.727 | 0.353 |
  | `dual_incident_same_vendor` | 0.636 | 1.000 | 1.000 | 0.833 | 0.727 | 0.353 |
  | `fiber_cut` | 1.000 | 1.000 | 1.000 | 0.600 | 1.000 | 0.727 |
  | `pon_dying_gasp` | 1.000 | 1.000 | 1.000 | 1.000 | 0.109 | 0.109 |
  | `pon_pon_port_down` | 1.000 | 0.680 | 1.000 | 1.000 | 0.680 | 0.549 |
  | the other three | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

  #426's storm families did their job for the two additive models (the v0.26.0 candidate split five
  storms; the GAM and the logistic regression split none) and only partly for the trees.
  **Every member merges `background_noise`**: 24 traps from 24 elements, 4.7 s apart, four of each
  vendor's enterprise subtree — exactly the shape #426 taught as a proxied storm. The formula's
  vendor gate (F76) is what keeps them apart; no feature here distinguishes the two.
- **What `make eval` reads now**: the champion decides the replay. Against the formula it is worse
  on `background_noise` (1.000 → 0.000), `camera_nvr` (→ 0.713) and `pon_pon_port_down` (→ 0.680),
  better on `dual_incident_same_vendor` (0.636 → 1.000), and equal on the other seven. The baseline
  was re-cut with exactly that reason (`eval/baselines/REBASELINE-LOG.md`); the gate guards this
  behaviour from here, per scenario. The pooled aggregate alone would have moved by 0.013.
- **Consequences**: the registered rule picked a member that is not the best on the hand-labelled
  corpus — the logistic regression is (0.909, failing only `background_noise`), tied within 0.001
  on the score. That is the rule working as registered, not a reason to re-register it after the
  fact; a maintainer who trusts the corpus over the generated suites has the tool for it: **pin the
  logistic regression** in Settings → Models, with that reason (audited). Site labels re-order the
  league in the slow loop either way. Not done here: a feature that separates a proxied storm from
  same-vendor background noise (the next training data question), and re-training after it.
- **Reproducing**: `make train-verify` re-evaluates every packaged member. Re-recording with this
  release's final code gives a different digest (the engine's sources changed after the recording);
  six streams re-recorded across train, valid and three test splits came back content-identical,
  so the published numbers are the code's. The provenance `seconds` is the resumed run's (a
  container restart interrupted the first); search and fit times are per member in each manifest.

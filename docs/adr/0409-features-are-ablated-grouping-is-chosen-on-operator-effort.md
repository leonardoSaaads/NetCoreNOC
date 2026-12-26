# 409. Features are ablated; grouping is chosen on operator effort; the bar is fixed before the test

Release: v0.26.0

- **Ablation** (`eval/synth/train.py`): every candidate feature is fitted with and without; one
  whose removal does not worsen validation log loss by at least 0.0005 nats is dropped. Measured on
  the shipped run (60 000 training and 30 000 validation rows, baseline 0.1404 nats):
  `class_episodes` (−0.0017: it hurt), `item_episodes` (−0.0001) and `same_ne` (+0.0002 —
  `entity_affinity` already carries it structurally) are dropped; `dt` (+0.0594) matters most by an
  order of magnitude, then `ne_episodes` (+0.0042), `entity_affinity` (+0.0038), `class_affinity`,
  `burst`, `same_class` (each ≈ +0.003); `hour` (+0.0006) is the weakest kept. Twelve are kept.
  The numbers are in the manifest and charted on the Judge screen.
- **Grouping is chosen on the operator's repair work**, not on the mean of four rates. The first
  objective was dominated by the ~2 250 single-alarm noise incidents in the validation streams and
  by the concurrency pairs, so it drove the join bias to the edge of its grid and split 43 % of
  real incidents. `repair_gestures` — one merge per extra piece of an incident, one move per
  foreign incident in a situation, per incident — prices a split and a contamination the way an
  operator pays for them. The biases are the **fewest gestures among the settings that pass every
  check of the quality bar on the validation streams** — its pooled checks on the pooled streams,
  its per-family checks on every family in them. The first rule (only `split_bag_intact_rate` ≤ the
  formula's) is what made the first test reading miss the bar; #420 records it.
- **Diagnosed before it was chosen**: of the activations that ended up away from their incident,
  the largest share had a same-incident candidate the model scored as linked but the situation's
  mean evidence did not clear the bias (grouping), then the model scoring every same-incident pair
  against (model), then no same-incident alarm recalled at all (recall) — the last dominant only
  for `port_flapping`, whose earlier raise has cleared. A top-k join statistic only slid along the
  same frontier, so it was not adopted.
- **The quality bar** (`QUALITY_BAR`) was fixed from the validation streams, from the paired
  stream-bootstrap of model − formula (95 %): pairwise F1 +0.005 [−0.001, +0.012], over-merge
  +0.020 [+0.014, +0.028], under-merge −0.032 [−0.044, −0.022], split-bag −0.016 [−0.133,
  +0.137], negatives respected +0.069 [+0.020, +0.145], repair gestures ×0.725 [0.659, 0.809].
  Tolerances are about twice those intervals. On every pooled test split: F1 and ARI ≥ 0.80 and
  ≥ formula − 0.02; over-merge ≤ 0.15 and ≤ formula + 0.05; under-merge ≤ 0.20 and ≤ formula;
  split-bag ≤ formula + 0.10; negatives respected ≥ formula − 0.02; repair gestures ≤ 0.90 ×
  formula. On every held-out family: repair gestures ≤ formula, under-merge ≤ formula + 0.05,
  over-merge ≤ formula + 0.10. **The argument is relative on purpose**: the model replaces the
  formula as the default, so the bar is that it does less harm than what it replaces, and on a
  family it never saw it costs operators no more repair work.
- **Missed means not written**: `make train` exits non-zero and writes only
  `linkmodel.manifest.json.candidate`, with every check and its value.
- **What the bar does not claim**: that the absolute numbers are good. On validation the model
  still splits a large share of the incidents of slow families (site power, NE reboots, planned
  work); the bar says it splits fewer than the formula and costs less repair, not that the problem
  is solved. The Judge screen shows the per-family numbers beside the headline.

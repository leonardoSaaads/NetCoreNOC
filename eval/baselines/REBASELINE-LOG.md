# Baseline re-cut log

Every entry here was written by `make eval-baseline REASON="…"` (`eval/harness.py --write-baseline
--reason`). The target refuses to run without a reason, so a baseline cannot be re-cut silently.

**Read this before trusting an unchanged `make eval` hash across releases**: the hash compares
*current* against *baseline*, so re-cutting the baseline moves it for a reason that is not a
behaviour change. Each entry records the digest replaced, the digest written, and which aggregate
metrics moved.

## 0.17.1 — v0.2.0.json

- **Reason**: v0.18.0 repairs F76: the built-in scorer no longer applies learned cross-element affinity to a pair on two different network elements whose trap OIDs are in different enterprise subtrees (scoring.cross_subtree_elements). Measured over the whole corpus: dual_incident pairwise_f1 0.6364->1.0000, ari 0.0000->1.0000, over_merge_rate 1.0000->0.0000; the other nine scenarios do not move and under_merge_rate stays 0.0000 on all ten. The gate is a deliberate correlation behaviour change, so the baseline is re-cut with it.
- **Replaced digest**: `f1ff642564635a7e92a8895bc38195e3ddf195229a6a05ce110356b0dd3d9131`
- **New digest**: `c19ccd99fe21d3def3f414db9eef3d594f9f7a5131b06315017cda7eda63dbbb`
- **Aggregate metrics that moved** (8):
  - ari: 0.999928 -> 1.0
  - dedup_ratio: 0.710593 -> 0.715602
  - distinct_alarms: 1952 -> 2252
  - entity_accuracy: 0.032275 -> 0.448046
  - over_merge_rate: 0.03125 -> 0.0
  - pairwise_f1: 0.999955 -> 1.0
  - quarantined: 400 -> 0
  - traps_ingested: 2747 -> 3147

## 0.26.0 — current.json

- **Reason**: v0.26.0 adds eval/corpus/dual_incident_same_vendor.json: two concurrent incidents on one vendor's elements, the case v0.18.0's vendor gate (F76) cannot separate. The additive formula merges them (pairwise_f1 0.6364, ari 0.0000, over_merge_rate 1.0000), measured identically on v0.25.0 at a53e6e1. The ten existing scenarios do not move on any metric. This build ships no model (DECISIONS #422), so the formula decides; the aggregate moves only by the new scenario's contribution.
- **Replaced digest**: `c19ccd99fe21d3def3f414db9eef3d594f9f7a5131b06315017cda7eda63dbbb`
- **New digest**: `1199ae7b3ce20454cc705f1bc6c62cd19bc2b18b1683d7da017bc8f67e66aa3a`
- **Aggregate metrics that moved** (7):
  - ari: 1.0 -> 0.99994
  - dedup_ratio: 0.715602 -> 0.717041
  - distinct_alarms: 2252 -> 2268
  - entity_accuracy: 0.448046 -> 0.45194
  - over_merge_rate: 0.0 -> 0.028571
  - pairwise_f1: 1.0 -> 0.999958
  - traps_ingested: 3147 -> 3163

## 0.27.0 — current.json

- **Reason**: v0.27.0: the packaged league's champion decides the replay, as on a fresh appliance (DECISIONS #424, #425); the additive formula is only the fail-safe. The champion is the random forest (random_forest:d2cdd3cd10c7): offline score 0.946, tied within 0.005 with logistic regression 0.947 and the GAM 0.948, first on the registered tie-break (fewest repair gestures, 0.352). Against the formula on this corpus it is WORSE on three scenarios and BETTER on one, and the gate now reads every scenario (#429): background_noise pairwise_f1 1.0000 -> 0.0000 (it merges unrelated same-vendor traps from different elements), camera_nvr 1.0000 -> 0.7131 and pon_pon_port_down 1.0000 -> 0.6800 (it splits two proxied storms); dual_incident_same_vendor 0.6364 -> 1.0000 (it separates the two same-vendor incidents the formula merged). The other seven scenarios do not move. Re-cut so the gate guards this behaviour from here; the regressions are recorded in DECISIONS #429 and the HANDOFF, not accepted silently.
- **Replaced digest**: `1199ae7b3ce20454cc705f1bc6c62cd19bc2b18b1683d7da017bc8f67e66aa3a`
- **New digest**: `686a915aed330140747574d2204d0d7cd415ad294b42de176eff92cc11ca54a8`
- **Aggregate metrics that moved** (12):
  - ari: 0.99994 -> 0.981069
  - over_merge_rate: 0.028571 -> 0.461538
  - pairwise_f1: 0.999958 -> 0.986559
  - under_merge_rate: 0.0 -> 0.055556
  - background_noise/pairwise_f1: 1.0 -> 0.0
  - background_noise/ari: 1.0 -> 0.0
  - camera_nvr/pairwise_f1: 1.0 -> 0.713056
  - camera_nvr/ari: 1.0 -> 0.0
  - dual_incident_same_vendor/pairwise_f1: 0.636364 -> 1.0
  - dual_incident_same_vendor/ari: 0.0 -> 1.0
  - pon_pon_port_down/pairwise_f1: 1.0 -> 0.68
  - pon_pon_port_down/ari: 1.0 -> 0.0

## 0.29.0 — current.json

- **Reason**: v0.29.0: the league is retrained (seven members, adverse training data, the ablation keeps the formula's three relations) and the judge's champion is now the decision tree. Against the v0.28 baseline it recovers camera_nvr, pon_pon_port_down and background_noise (each to 1.0), keeps fiber_cut and dual_incident at 1.0, drops the pooled over-merge rate from 0.46 to 0.03 and the under-merge rate from 0.06 to 0; it merges the two concurrent incidents of dual_incident_same_vendor (pairwise F1 1.0 -> 0.64). GAM, random forest, logistic regression and k-NN keep that scenario at 1.0 and stand in shadow; the trade is recorded in ADR #439 and the CHANGELOG.
- **Replaced digest**: `686a915aed330140747574d2204d0d7cd415ad294b42de176eff92cc11ca54a8`
- **New digest**: `1199ae7b3ce20454cc705f1bc6c62cd19bc2b18b1683d7da017bc8f67e66aa3a`
- **Aggregate metrics that moved** (12):
  - ari: 0.981069 -> 0.99994
  - over_merge_rate: 0.461538 -> 0.028571
  - pairwise_f1: 0.986559 -> 0.999958
  - under_merge_rate: 0.055556 -> 0.0
  - background_noise/pairwise_f1: 0.0 -> 1.0
  - background_noise/ari: 0.0 -> 1.0
  - camera_nvr/pairwise_f1: 0.713056 -> 1.0
  - camera_nvr/ari: 0.0 -> 1.0
  - dual_incident_same_vendor/pairwise_f1: 1.0 -> 0.636364
  - dual_incident_same_vendor/ari: 1.0 -> 0.0
  - pon_pon_port_down/pairwise_f1: 0.68 -> 1.0
  - pon_pon_port_down/ari: 0.0 -> 1.0

## 0.29.0 — current.json

- **Reason**: v0.29.0's focused round (ADR #442) retrains the league on incidents spread over time and adds two corpus scenarios, the field review's DWDM fibre cut at its script's pace (pairwise_f1 0.94) and ten times slower (0.39). The judge's champion is now logistic regression. dual_incident_same_vendor 0.64 -> 1.00 (the first round's trade is gone). background_noise 1.00 -> 0.00: its 24 traps are twelve devices sending two traps under one vendor subtree 56 s apart, labelled unrelated; the retrained league groups each device's two traps, which is the behaviour the round was asked for (alarms of one element minutes apart are one situation) and the one this scenario labels the other way. Every other scenario keeps its numbers.
- **Replaced digest**: `1199ae7b3ce20454cc705f1bc6c62cd19bc2b18b1683d7da017bc8f67e66aa3a`
- **New digest**: `f0fb86527f168682ad365bf0b9cea2671038b9e25fd41d97675feb3774af5489`
- **Aggregate metrics that moved** (19):
  - ari: 0.99994 -> 0.999877
  - dedup_ratio: 0.717041 -> 0.719501
  - distinct_alarms: 2268 -> 2306
  - entity_accuracy: 0.45194 -> 0.450564
  - over_merge_rate: 0.028571 -> 0.4375
  - pairwise_f1: 0.999958 -> 0.999912
  - root_top1: 1.0 -> 0.857143
  - traps_ingested: 3163 -> 3205
  - under_merge_rate: 0.0 -> 0.02381
  - background_noise/pairwise_f1: 1.0 -> 0.0
  - background_noise/ari: 1.0 -> 0.0
  - dual_incident_same_vendor/pairwise_f1: 0.636364 -> 1.0
  - dual_incident_same_vendor/ari: 0.0 -> 1.0
  - dwdm_staged_fibre_cut/pairwise_f1: None -> 0.941176
  - dwdm_staged_fibre_cut/ari: None -> 0.627451
  - dwdm_staged_fibre_cut/entity_accuracy: None -> 0.368421
  - dwdm_staged_fibre_cut_slow/pairwise_f1: None -> 0.388235
  - dwdm_staged_fibre_cut_slow/ari: None -> 0.102815
  - dwdm_staged_fibre_cut_slow/entity_accuracy: None -> 0.368421

## 0.30.0 — current.json

- **Reason**: ADR #546: snmpTrapAddress.0, snmpTrapCommunity.0 and snmpTrapEnterprise.0 are a forwarder's framing and no longer an alarm's instance. In the two DWDM scenarios every trap carries snmpTrapAddress.0 equal to its device, which made the device's own address the instance: two raises of one class on one node were merged into one alarm. They are two alarms now (distinct_alarms 19 -> 21, one per raise), pairwise_f1 and ARI rise, root_top1 (slow) rises; entity_accuracy falls 0.3684 -> 0.3333 only because its purity counts the same 7 correct alarms over 21 instead of 19 (the predicted entity, the node, is unchanged). No other scenario moved.
- **Replaced digest**: `f0fb86527f168682ad365bf0b9cea2671038b9e25fd41d97675feb3774af5489`
- **New digest**: `0c08a12464149ee1b151981594c87ddfafef02ccab2704d0fff0112cbf9ac2dd`
- **Aggregate metrics that moved** (14):
  - ari: 0.999877 -> 0.999866
  - dedup_ratio: 0.719501 -> 0.720749
  - distinct_alarms: 2306 -> 2310
  - entity_accuracy: 0.450564 -> 0.449784
  - over_merge_rate: 0.4375 -> 0.454545
  - pairwise_f1: 0.999912 -> 0.999904
  - root_top1: 0.857143 -> 0.866667
  - under_merge_rate: 0.02381 -> 0.022727
  - dwdm_staged_fibre_cut/pairwise_f1: 0.941176 -> 0.941538
  - dwdm_staged_fibre_cut/ari: 0.627451 -> 0.744526
  - dwdm_staged_fibre_cut/entity_accuracy: 0.368421 -> 0.333333
  - dwdm_staged_fibre_cut_slow/pairwise_f1: 0.388235 -> 0.412371
  - dwdm_staged_fibre_cut_slow/ari: 0.102815 -> 0.150883
  - dwdm_staged_fibre_cut_slow/entity_accuracy: 0.368421 -> 0.333333

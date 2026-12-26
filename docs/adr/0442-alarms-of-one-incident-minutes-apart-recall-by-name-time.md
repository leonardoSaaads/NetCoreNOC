# 442. Alarms of one incident minutes apart: recall by name, time-spread data, `cross_ref` kept

Release: v0.29.0

- **Context**: a field review — *"the models were trained on cascading alarms, many alerts at once;
  the most common situation is one incident whose alarms arrive at different times"*, with a
  twenty-trap DWDM fibre cut (degradation, break, services, protection, repair) as its example. The
  analysis of the v0.29.0 training set (`docs/correlation.md`, *Alarms at different times*):
  92 % of the positive training mass was pairs under ten seconds apart; per time-gap band, the
  univariate information of every feature (SelectKBest's ANOVA F and mutual information, written
  here) collapsed past a minute, leaving `same_ne`/`entity_affinity` (ρ 0.97, one signal) and
  nothing that relates two elements; every member grouped 33-41 % of an incident's alarm pairs one
  to thirty minutes apart and 20-27 % beyond; and of the alarms whose incident's last alarm was one
  to thirty minutes earlier, 18-26 % could reach none of its open alarms through recall, 10-14 %
  were scored no by the model, 21 % (beyond five minutes) found their situation already closed.
- **Decision**:
  - **Recall by name** (`retrieval.py`): two more bounded rings — the traps that name this
    element's management address, and the element each address this trap names — so a far end ten
    minutes later is scored from the first trap on. Per activation at most `(1 + 4) × 8` more reads.
  - **Time-spread data** (`eval/synth/spread.py`): five training families whose alarms arrive
    minutes to an hour apart (a staged link failure — the review's script on a routed link —, a slow
    card failure, a degrading PON feeder, an upstream loss with protocol timers, a staged power
    failure), a regime that stretches some incidents and places isolated alerts on the very elements
    an incident touches, far-end addresses in the traps of half the vendors, and three splits
    (`train_spread` 48, `valid_spread` 16, `test_spread` 32). The judge averages **seven** suites.
  - **Weight per activation, kept**: the league was trained twice on the same rows — once with the
    weight balanced over time-gap bands (`train.balance_gaps`: each band's share to its square
    root, in training and in the validation loss), once without. On the validation streams the
    balanced league grouped a few more of the far pairs, but cost bursts (0-10 s pairs grouped
    0.93-0.96 against 0.97-0.98) and repair gestures on every validation split for five of seven
    members; the unbalanced one had the fewest gestures of the two (and of the first round's
    league) on every split for gradient-boosted trees, XGBoost and the random forest. It ships;
    `--weights balanced` reproduces the other.
  - `cross_ref` joins the features the ablation always keeps (recall now proposes by it), and the
    corpus gains the review's fibre cut at its script's pace and ten times slower, among isolated
    alerts.
  - A focused round: half the trials, the grouping grid trimmed to the region every earlier member
    chose from (42 settings), test draw 5.
- **Measured and not done**: the balanced weight (above), capping each incident's weight (worse on
  both counts), two models
  either side of a minute (better row log loss, worse grouping), and taking the join evidence over a
  situation's strongest pairs instead of all of them (fewer repair gestures, but concurrent
  incidents merged more: pairwise F1 on `valid_concurrency` 0.82 → 0.70 at one pair). The
  five-minute clear hold (#410) is unchanged: a situation whose every alarm cleared is resolved, and
  reopening it for a later alarm is a product decision, not a model's.
- **Result** (dataset `e217e9d43cde21ad`, numbers in `CHANGELOG.md`): on the same test streams the
  league groups more of an incident's far pairs than the first round's — the tree ensembles most
  (random forest 48 % → 60 % one to five minutes apart, 17 % → 36 % five to thirty, repair gestures
  1.21 → 1.08 per incident) — while logistic regression and the GAM stay level. The judge's
  champion is logistic regression, level with the first round's champion on that traffic (gestures
  1.19 both) and better on the corpus: `dual_incident_same_vendor` back at 1.0, the review's DWDM
  fibre cut at 0.94 at its pace and 0.39 ten times slower. **The trade**: `background_noise` falls
  from 1.0 to 0.0 — twelve devices each sending two traps a minute apart under one vendor subtree,
  labelled unrelated, now grouped per device, which is the behaviour this round was asked for.
  `make eval` is re-baselined with that reason. Gradient-boosted trees early-stopped at 500 rounds,
  over the latency budget: it scores in shadow and never decides.

# 408. The generated training set: families, held-out families, what it cannot produce

Release: v0.26.0

- **Decision**: `eval/synth/` generates appliance histories — a seeded estate (vendors, elements,
  ONUs, links), incident families (fibre cut, optical degradation, power, BGP after link, card
  failure, flaps, maintenance, storms, concurrent incidents, …) and randomised nuisances (noise
  traps, chatter, clock skew, missing clears, interface-addressed peers) — encodes every trap as
  BER, parses it with the appliance's own parser and runs it **through the real `Engine`**, so
  the features trained on are the features served (no train/serve skew).
- **Splits** (`dataset.py`): streams, never pairs, are the unit — an incident's pairs never straddle
  train and test. `train`, `train_long` (older 70 % for training, newer 30 % as `test_time`),
  `valid` (the only data tuning ever reads), `test_iid`, `test_concurrency`, and two **whole
  held-out families** sets, `test_optical` and `test_protocol`, whose families never appear in
  training or validation.
- **Never tuned on** `eval/corpus`, the lab, or any test split. The bar (#409) is fixed from
  validation before the test splits are read once.
- **What it cannot produce**: a real vendor's undocumented trap semantics; operators' naming
  habits; topology the estate model does not have (DWDM, microwave, SD-WAN overlays); incident
  families nobody wrote; the joint distribution of a real network's faults. The held-out families
  measure generalisation *across the generator's own families*, which is necessary and not
  sufficient; the site adaptation (#411) is how a real network corrects it.

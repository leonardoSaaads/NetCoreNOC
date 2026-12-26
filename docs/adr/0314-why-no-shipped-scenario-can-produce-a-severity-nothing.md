# 314. Why no shipped scenario can produce a severity: nothing clears

Release: v0.16.7

- **Decision**: record the cause rather than weaken the gate. `SEVERITY_MIN_CLOSED = 50` stays.
- **Reason**: the severity learner's second gate, `confirm_ordinality`, validates a candidate
  ranking against **observed alarm lifetimes**, and a lifetime needs a close. The corpus closes
  **one alarm in ten scenarios**. So severity is unknowable here not because the vocabulary is
  missing but because **the corpus never lets anything end** — which is a property of the corpus,
  not of the learner, and lowering the gate to make a chart draw would be fabricating the very
  ordering the module exists to refuse.
- **Measured**: `varbind_profile.role` across all ten scenarios holds only `NULL` and `entity` —
  **never `severity`**, so no candidate is ever even nominated. Closed alarms: `flapping_noise` 1,
  every other scenario **0**. Varbind rows reaching `SEVERITY_MIN_OBS = 200`: 9 on the
  three-scenario estate, so gate one is within reach and gate two is not.
- **What a later release needs**: a corpus scenario in which alarms clear — `eval/corpus/` has ten
  and `flapping_noise` is the only one that closes anything. v0.17.0's corpus work.

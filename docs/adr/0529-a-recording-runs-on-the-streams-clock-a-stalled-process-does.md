# 529. A recording runs on the stream's clock: a stalled process does not swap its probe

Release: v0.31.0

- **Context**: CI failed `test_a_recording_captures_the_full_feature_vector` once with
  `{0, 15} == {15}`: part of a recording carried no feature vector. The recorder's probe runs under
  `SafeScorer`, whose per-call budget (0.5 s) is **wall-clock** and degrades for good after one call
  over it. Late in the suite, under coverage, full garbage collections of the test session's heap
  measured 0.43–0.53 s; one landed inside a scoring call, the probe fell back to the formula
  mid-stream, and every later candidate was recorded without its vector — silently.
- **Decision**: the recorder (`eval/synth/record.py`) lifts the budget on each activation
  (`budget_s = inf`): a recording runs on the stream's clock, and a stall of its own process is not
  a slow scorer. Any other degradation — an exception, a non-finite logit — still happens, and the
  recording is then **refused** (`RecordingError`) instead of written with empty candidates.
- **Consequences**: two tests. One makes every scoring call read as a full second; it fails with
  `{0, 15}` without the change and passes with it. The other breaks the probe and expects the
  refusal. The appliance is unchanged: there one over-budget call still degrades to the formula,
  audited and warned. Not changed here, and worth deciding apart: a single GC pause in a large
  long-lived process can trip that one-strike budget.

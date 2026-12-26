# 37. New fault and abuse scenarios are engine-driven tests, not scored corpus additions

Release: v0.1.0 – v0.4.0

- **Decision**: author them through the declarative DSL and assert the outcome; the scored corpus
  stays frozen. (v0.4.0)
- **Reason**: adding scored scenarios changes the denominators and moves the gated metrics off the
  frozen baseline, for no benefit — a scenario's *correctness* is exactly what a targeted assertion
  checks.

# 68. Feedback is idempotent per `(situation, verdict)`

Release: v0.7.1

- **Decision**: a *changed* verdict is a legitimate correction and applies once. (v0.7.1, F36)
- **Reason**: the effect is bounded by the **shape of the data** rather than by a policy someone can
  tune wrong — two possible verdicts, so total influence is bounded at two applications whatever
  anyone posts. A rate limiter only paces an attack. The cost is stated: an operator who genuinely
  wants to reinforce the same verdict twice cannot, and that is correct, because the second carries
  no new information.

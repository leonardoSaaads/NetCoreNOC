# 105. The alarm-observation row is written per activation, not per trap

Release: v0.8.0

- **Decision**: per activation. (v0.8.0)
- **Reason**: measured — 3 159 traps produced 2 256 activations, a ratio of **0.7142**, agreeing
  with the harness's independently computed 0.7156. The 903 extra rows would be re-fires that **by
  construction never reached the scorer**, so no pair row could reference them: a 40 % increase in
  write volume on the ingest path, inside the batch lock, buying rows nothing can join to.

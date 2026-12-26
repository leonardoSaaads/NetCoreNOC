# 410. A cleared situation is held open for a bounce

Release: v0.26.0

- **Decision**: when every member of a situation has cleared, it is not resolved at once; it stays
  live for `CLEAR_HOLD_S` = 300 s, and an alarm that re-raises inside the hold rejoins it. The
  maintenance sweep resolves it (`self_cleared`) once the hold has passed with nothing raised.
- **Reason**: measured on generated flapping and power-bounce families, immediate resolution split
  one incident into several situations — the dominant under-merge cause after the window itself.
  Five minutes is the X.733/ITU-T M.3703 practice of alarm hysteresis, applied to situations.

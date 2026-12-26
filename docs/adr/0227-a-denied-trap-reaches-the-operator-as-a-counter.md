# 227. A denied trap reaches the operator as a counter and a warning, never as a log line

Release: v0.15.2

- **Decision**: `receiver.denied > 0` raises an entry in `operator_warnings()` naming the count and
  the configured allowlist, evaluated where the warnings already are — per request, off the trap
  path. The receiver counters and `queue_depth` also render on the Overview (#222). No logging is
  added to `datagram_received`.
- **Reason**: principle 4. A counter incremented and reported is the right answer for anything that
  happens per trap, and the console already renders `warnings` as a banner above the work area on
  every screen — so the cheapest correct channel is the one that exists.
- **Measured**: F68 — an allowlist that refuses every source produced 0 log lines, `warnings: []`,
  and 0 rendered counters, in an arm whose control accepted all 8 traps.

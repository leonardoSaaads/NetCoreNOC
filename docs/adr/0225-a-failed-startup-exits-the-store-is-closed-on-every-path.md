# 225. A failed startup exits; the store is closed on every path

Release: v0.15.2

- **Decision**: `runner.run` opens the store inside a `try:` whose cleanup always closes it, and the
  cleanup's `await asyncio.gather(*tasks)` no longer lets a failed task's exception skip the drain,
  the final maintenance pass and `store.close()`. The original exception still propagates, so the
  process still fails — it fails *and exits*.
- **Reason**: an appliance that hangs is worse than one that crashes, because every restart policy
  written for it (`Restart=on-failure`, `restart: unless-stopped`) is keyed on exit. Rejected:
  making the `aiosqlite` thread a daemon, which would be reaching into a dependency to paper over a
  cleanup path this code owns.
- **Measured**: F66 — five treatments needed `SIGKILL` after 32.0 s; two controls exited in 0.5 s
  and 12.1 s. After the repair, the same five exit on their own.

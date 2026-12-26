# 52. The scoring contract types are `NamedTuple`s, not frozen dataclasses

Release: v0.6.0

- **Decision**: named tuples, with the terms a `tuple`. Measured **4.7×** faster than the dataclass
  and **+3.5 %** end-to-end on a full corpus replay — scoring was never the bottleneck. (v0.6.0)
- **Reason**: the rare case where the faster option is also the *stricter* one. A named tuple is
  genuinely immutable rather than raising on assignment, and returning a tuple means a scorer hands
  out its explanation rather than lending a mutable list. A "skip the guard for the built-in scorer"
  fast path was **rejected**: complicating the fail-safe wrapper to recover a fraction of 3.5 % is a
  bad trade.

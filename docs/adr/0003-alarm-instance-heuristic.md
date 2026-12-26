# 3. Alarm instance heuristic

Release: v0.1.0 – v0.4.0

- **Decision**: `ifIndex` when present, else the first payload varbind's value, else empty; capped
  at 120 characters. (v0.1.0)
- **Reason**: `ifIndex` is the standard instance for the built-in link traps, and for vendor traps
  the first payload varbind is in practice the entity identifier. A volatile one degrades dedup
  gracefully rather than breaking it.

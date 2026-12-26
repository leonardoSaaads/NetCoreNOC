# 362. A window stores both instants and its IANA zone; a city label is never stored

Release: v0.21.0

- **D2 is "mandatory time zones", and the schema is where that becomes true.** `starts_at` and
  `ends_at` are epoch seconds — the same type every other instant in this database has — and `tz`
  is the canonical IANA name beside them. Neither replaces the other.
- **Why not instants alone**: a window declared as *"22:00 to 06:00, Brasília"* across a DST
  transition is **not** a fixed number of seconds. The wall clock is the operator's intent; the
  instants are what the check compares against. Keeping only the instants loses the intent, and
  `extend` on such a window would move the wrong edge.
- **Why not the label**: three of the cities the maintainer named — Washington, Brasília, Beijing —
  have **no zone of their own** (`America/Washington`, `America/Brasilia` and `Asia/Beijing` are
  all invalid against this build's own `zoneinfo`). Storing the label would store something
  `ZoneInfo` cannot load. The picker shows cities; the column holds `America/New_York`,
  `America/Sao_Paulo`, `Asia/Shanghai`.
- **A naive datetime is rejected** at the API rather than assumed to be UTC or to be the
  appliance's local zone (`AwareInstant`, `api/models_maintenance.py`). *"10:00"* means nothing
  without a place, and an appliance that guessed would schedule Brasília for Riyadh's hour — the
  exact failure D2 exists to prevent.

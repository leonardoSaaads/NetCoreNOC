# 81. The module-size guard ships with a shrink-only debt allowlist, installed before the move

Release: v0.7.2

- **Decision**: add the guard **against the unmodified tree**, before anything moves. (v0.7.2)
- **Reason**: installing it first matters as much as its content — every later step is then measured
  by a rule that predates it, so the guard cannot have been shaped to fit the outcome. The *may not
  grow* clause stops an allowlisted module absorbing new code because it is already exempt.

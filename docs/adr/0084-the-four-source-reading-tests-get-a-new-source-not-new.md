# 84. The four source-reading tests get a new source, not new assertions

Release: v0.7.2

- **Decision**: point them at the concatenated package; two scanned tokens change spelling because
  that is the decorator object's literal new name. (v0.7.2)
- **Reason**: relaxing them to make a refactor look cleaner is the trade this release exists to
  refuse. A silently-vacuous guard is worse than a deleted one, so the helper **refuses a module it
  has not been told where to place** and asserts a floor on the concatenated length.

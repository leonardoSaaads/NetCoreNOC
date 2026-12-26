# 34. Rebrand to NetCoreNOC — a gated rename

Release: v0.1.0 – v0.4.0

- **Decision**: package, environment prefix, cookie and CSRF header renamed, with the legacy
  variables accepted for one version. (v0.4.0)
- **Reason**: the rename changes names, never behaviour, and the gate proves it: 226 tests green
  under the new package name and a **byte-identical** `make eval` delta against the frozen baseline.
  Only the printed header brand changed.

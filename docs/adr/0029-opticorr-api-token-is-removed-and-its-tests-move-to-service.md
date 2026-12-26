# 29. `OPTICORR_API_TOKEN` is removed, and its tests move to service tokens

Release: v0.1.0 – v0.4.0

- **Decision**: setting it is a hard startup error naming the migration path; the retained tests
  mint a real admin service token. (v0.3.0)
- **Reason**: a deliberate behaviour change, and the replacements are stronger — they pin the
  hard-error behaviour *and* prove the sanctioned replacement grants the same access.

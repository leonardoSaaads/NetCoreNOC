# 122. The partition metrics move into the package; the harness re-exports them

Release: v0.9.0

- **Decision**: move them. Verified byte-identical `make eval` output before and after. (v0.9.0)
- **Reason**: a copy in each place is a **second implementation of one decision**, and the failure
  mode is specific — the two would agree until one was tuned, and the release's headline metric
  would then differ between the harness and the report with nothing to notice.

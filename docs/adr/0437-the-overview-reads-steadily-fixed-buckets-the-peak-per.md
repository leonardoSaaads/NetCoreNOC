# 437. The Overview reads steadily: fixed buckets, the peak per bucket, the work beside the host

Release: v0.29.0

- **Context**: every refresh re-cut the activity buckets at the instant it was asked and read one
  instant per bucket, so a burst between readings vanished and reappeared and the chart changed
  shape on each refresh — the Grafana quantisation artefact. *Is the appliance keeping up* drew only
  the host. Cards beside each other ended at different heights.
- **Decision**: buckets end on a multiple of their width; a bucket's value is the peak over eight
  sub-readings; *now* is the count at this instant. Two `host_sample` columns (migration 0028):
  `traps_per_s`, a difference of the receiver's own counter over the 30 s interval (NULL for the
  first interval, never a made-up zero), and `latency_ms`, the engine's batch p95 (a bucket's worst).
  Planned work is three counts and the next three windows; Top assets shows the same six rows as
  Situations; the severity card fills its row.

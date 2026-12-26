# 380. Host readings are persisted, and the Overview's range reaches SQL

Release: v0.22.0

- **The defect (F154, item 5).** The Overview's range control offered 15 minutes to 7 days, and the
  four host charts drew the same in-memory two-hour ring whatever was picked. A restart emptied it.
  The control changed the axis labels and nothing else.
- **`host_sample` (migration 0022), one row per 30 s sample, pruned at seven days** — the longest
  range offered, so a row older than that could never be asked for. `WITHOUT ROWID`, keyed on the
  instant: one INSERT and one bounded DELETE per sample, off the ingest path.
- **`GET /api/resources?range_s&buckets` answers bucket means in SQL**; the queue is the bucket's
  MAX, because a mean draws a burst that filled the queue as a quiet bucket. An unsampled bucket is
  `null`, never `0` (#289). `measured_from` says how much of the window was measured.
- **The window ends on a bucket boundary**, so two polls inside one bucket read the same buckets and
  the chart does not shimmer; it also makes the response stable enough for the declaration tests.
- **The browser ring was removed**, not kept beside it: two sources for one chart is how the chart
  came to disagree with its range. The top bar's sparklines keep the appliance's own two-hour ring,
  which is what a glance needs.

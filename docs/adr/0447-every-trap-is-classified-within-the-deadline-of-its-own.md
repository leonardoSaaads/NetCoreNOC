# 447. Every trap is classified within the deadline of its own arrival, or counted

Release: v0.31.0

- **Decision**: the classification KPI is per trap. Each trap's clock runs from its own arrival —
  the kernel's receive stamp when the ingest process has one (#449), otherwise the read — to the
  commit of the batch that placed it, which is the instant every reader can see where it went.
  `engine/operate/deadline.py` keeps the latencies (p50/p95/p99, worst), and counts a trap that
  missed: classified late, lost to a rolled-back batch (F11), or dropped at a full queue.
  `NETCORENOC_CLASSIFY_DEADLINE_S` (default 60). `GET /api/stats` publishes it as
  `classification`, a miss is an operator warning, and `/readyz` reports not-ready while the
  oldest queued trap is already past its deadline.
- **The batch lock is held for `BATCH_BUDGET_S` (250 ms) at most**: a batch is committed in
  time-bounded slices, so the console and the API do not freeze behind a storm. Measured before:
  up to 8.6 s per 500-trap batch on an activation storm.
- **Reason**: the brief's KPI — a trap arriving 20 s after another still has its own minute — had
  no instrument. The one latency the appliance kept was a p95 of committed batches only, so a
  storm's losses and its per-trap waits were both invisible. What a storm costs a trap is the
  time it waits behind the traps that arrived before it; that is now what is measured.

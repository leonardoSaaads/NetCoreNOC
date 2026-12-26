# 298. Two limits that fail in opposite ways, and the compose file says which

Release: v0.16.4

- **Decision**: `docker-compose.yml` gains `deploy.resources` — **1.0 CPU** and **512 MiB**, with
  0.25 CPU and 128 MiB reserved — and `docs/install.md` states **what happens when each is hit**
  rather than only what each is set to.
- **Reason the consequence is the deliverable and not the number**: the two fail in completely
  different ways. Memory is an **OOM kill**: `restart: unless-stopped` brings the process back and
  the WAL means the database survives, but every trap in flight is lost **and no ingest gap is
  recorded**, because the gap counter lives in the process that died. That is the one failure this
  appliance cannot account for afterwards. CPU is a **throttle**: correlation falls behind, the
  queue grows, `queue_depth` climbs in the health control, and overflow *is* counted as a gap.
  Visible and recoverable. So the guidance is *raise memory before CPU* — one costs latency you can
  see, the other costs traps you cannot.
- **Where the numbers come from**: the appliance is one asyncio process, one SQLite file, one
  bounded queue. `tests/test_perf.py::burst` drives 100 000 traps in a second through the real
  path; 512 MiB is about four times that and leaves the page cache room. One CPU is what a single
  event loop is bounded by anyway.
- **Trade-off accepted**: a limit that is too generous protects the host less. Taken deliberately —
  the failure mode of a tight memory limit on a trap collector is silent data loss, and this
  project would rather bound the blast radius of a runaway than the appliance's ordinary work.

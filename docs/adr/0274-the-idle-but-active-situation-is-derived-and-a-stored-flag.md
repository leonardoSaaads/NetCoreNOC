# 274. The idle-but-active situation is DERIVED, and a stored flag would be a cached clock

Release: v0.16.2

- **Decision** (decision 2): a situation that is live, untouched since the cutoff and still holding an
  active alarm stays `status='open'`/`'new'` and is **derived** at read time. No fourth status, no
  column, **no migration `0016`**.
- **Reason**: staleness is a function of `now`. A stored flag is a cache of a clock reading and is
  wrong between every pair of sweeps — it would say `stale=0` for the 3 599 seconds after a pass and
  be a lie for most of them. Deriving it makes the answer correct at the instant it is asked, which
  is the only instant it is asked.
- **Why not a fourth status**: Part VII's rule, and the arithmetic behind it — `LIVE` is read by the
  sweep, the engine's state reload, the scope resolution, the `open_situations` stat and three
  console tabs. A fourth value is six readers' worth of work to express a fact that `updated_at` and
  `situation_alarm.status` already carry between them.
- **Reachability, which is the risk this decision takes on**: a derived state nothing computes does
  not exist. `store.idle_active_situations` is the one expression, it is served through
  `/api/stats`, and `test_lifecycle.py::test_the_sweep_partitions_the_idle_population` asserts the
  two halves are disjoint and that **both are non-empty** on the same fixture — a partition with an
  empty arm is the failure this guard is written against.
- **Trade-off accepted**: two `SELECT id` statements per maintenance pass where there was one, over
  the population the sweep already scanned and under the lock it already holds. The pass runs every
  five seconds and off the ingest path, so the cost is paid where this project has always been
  willing to pay it.

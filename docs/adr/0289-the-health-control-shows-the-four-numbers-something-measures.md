# 289. The health control shows the four numbers something measures, and invents none

Release: v0.16.4

- **Decision** (decision 2): the navbar's health control shows **queue depth**, **p95 latency**,
  the **derived trap rate** with its window, and the **receiver's denied/dropped counters**, with
  one summary word derived from them. CPU, RAM, disk and the ten-minute sparkline are **deferred to
  v0.16.5**, which is the release that owns a stored series.
- **Reason**: `/api/stats` already serves every number above and the console already renders them
  on one screen — the shape that made v0.15.2's health work cheap twice. A host figure has no
  source: `psutil` is a dependency and directive 9 forbids it, `/proc` is Linux-only and would put
  a platform assumption in a product that has none, and `resource.getrusage` measures this process
  rather than the host an operator is asking about.
- **Measured**: `grep -rn "psutil\|import resource\|getrusage\|/proc/" src/` returns **nothing** —
  so the alternative is not "read what is there", it is "add a source". A health control that
  invents a number is worse than one showing four true ones.
- **Trade-off accepted**: an operator asking *"is the box out of memory"* still cannot answer it
  here. The honest reply is that this appliance has never measured that, and the control says which
  four things it does measure rather than implying it measures the machine.

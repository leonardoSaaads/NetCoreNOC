# 306. A series comes from the read the console already makes, at a limit the route already accepts

Release: v0.16.6

- **Decision** (decision 3): **no new route and no new route parameter.** The host series come from
  `/api/stats.resources`, already on every poll. Situations over time comes from
  `GET /api/situations?limit=500` — a bound the handler already clamps at 500. Alarms over time
  comes from `GET /api/timeline?since=…&limit=1000`, whose parameters v0.16.1 registered. Queue
  depth and p95 come from a **bounded client-side ring**, on #222's precedent for the trap rate:
  the appliance serves the counter and the client keeps its own short history and says so.
- **Every series' axis is the span it actually covers**, derived from the oldest datum returned and
  never from the window that was requested. That is the honesty mechanism, and it is structural: a
  reader who asks for seven days and is shown sixteen seconds has been told so by the axis.
- **Measured** on a live appliance holding 1 976 traps and **181 750** `dataset_pair` rows:
  `/api/stats` **4.1 ms**, `/api/situations?limit=500` **2.5 ms**, `/api/timeline?limit=1000`
  **8.3 ms**, `/api/graph` 3.8 ms, `/api/promotion` 4.3 ms — and
  `/api/dataset/retention` **32.6 ms**, which is the one that stays behind the on-demand control it
  already had.
- **Measured, and it is why the axis rule exists**: `/api/timeline?limit=1000` came back **full —
  1 000 marks spanning 15.6 seconds** — on this corpus. A chart titled *"last 7 days"* drawn from
  that page would have been wrong on its first render, on the appliance this release was built
  against.

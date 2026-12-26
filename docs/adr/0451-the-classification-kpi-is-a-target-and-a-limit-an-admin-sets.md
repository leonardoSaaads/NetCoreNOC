# 451. The classification KPI is a target and a limit an admin sets; it measures, never discards

Release: v0.31.0

- **Decision**: each trap's decision latency — from its own arrival (#447) to the commit that
  placed it — is counted against a **target** (default 60 s) and a **limit** (default 120 s), set
  by `NETCORENOC_KPI_TARGET_S` / `NETCORENOC_KPI_LIMIT_S` and overridden without a restart by an
  admin on Settings (`POST /api/config`, audited as `config.change`; `meta` row `config.kpi`). A
  trap past either is still classified. Past the limit it raises a warning; past the target it is a
  number on the Overview.
- **What is kept**: cumulative counts, p50/p95/p99 over the last 4 096, the worst, Zabbix's delay
  buckets (5 s, 10 s, 30 s, 1 min, 2 min, 5 min, 10 min, more), and per 30 s interval the classified
  count and rate, the p95 and worst latency, the counts past each threshold, the backlog's **peak**
  and the spool's size — `host_sample` columns (migration 0030), drawn by the Overview's trap
  pipeline for any range.
- **Reason**: the brief set one minute and recommended two; a single threshold could not say "late"
  apart from "failed". The queue chart it replaces sampled one instant every 30 s and drew a storm
  that came and went between two samples as zero.

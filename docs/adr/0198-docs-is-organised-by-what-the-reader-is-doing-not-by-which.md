# 198. `docs/` is organised by what the reader is doing, not by which release produced it

Release: v0.15.0

- **Decision**: one file per reader task at the top of `docs/` — install, configure, operate,
  console, correlation, security, troubleshoot, architecture — plus an index, the open findings, the
  decision log, the pre-registered analysis plans, and `docs/plans/` for releases that do not exist
  yet.
- **Reason**: it is the shape Zabbix, Grafana and Prometheus use, and the reason they use it is that
  a reader knows what they are trying to do and does not know which release did it.

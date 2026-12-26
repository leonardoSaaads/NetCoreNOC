# 138. The drift check reports through the warning channel, and writes no audit row

Release: v0.9.2

- **Decision**: the operator-warning channel plus the bias report. **No new action in the frozen
  catalog.** (v0.9.2)
- **Reason**: the catalog records **events** — something a principal did, or a behaviour that
  changed. A drift *detection* changes no behaviour and no principal did it. Durability, the only
  thing an audit row would add, is better provided by the report, which re-derives the count on
  every run.

# 460. The NOC is measured by two clocks per queue cycle, and a miss reports its overrun

Release: v0.31.0

- **Decision** (`engine/noc/kpi.py`, `noc_case_cycle`): every entry into the NOC queue — the
  situation opened, automation did not conclude, a person posted on a pending case, a next update
  came, an owner released it — is a cycle. Its **take** clock runs from entering the queue to the
  first take: critical 25 minutes, major 1 hour, minor (and below) 2 hours, the priority derived
  from the situation's severity when it enters. Past the target it keeps counting and reports the
  overrun. Its **document** clock runs from the take to a complete customer update: 30 minutes. A
  cycle that ends untaken is *withdrawn* and not charged. The handbook's update cadence (working:
  30 min / 2 h / 6 h, pending: 1 h / 3 h / 6 h) is shown beside a next update as advice, not
  enforced. `GET /api/noc/cases/kpis` sums a window: met, missed, late, median, total overrun, per
  priority.
- **Reason**: "Critical 25 minutes, Major 1 hour, Minor 2 hours to be taken… count how long it
  passes until taken", "half an hour to fill in the information". A maintenance window three days
  out is a legitimate next update, so the cadence advises rather than refuses.

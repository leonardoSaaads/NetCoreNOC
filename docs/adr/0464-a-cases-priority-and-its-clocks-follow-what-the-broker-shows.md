# 464. A case's priority and its clocks follow what the Broker shows

Release: v0.31.0

- **Decision** (`store/noc_cases.py`, `engine/noc/case_ops.py`, `engine/noc/kpi.py`, migration
  `0036`): a case is dispatched — and re-queued — at the worst severity the Broker shows for its
  situation: its own (autonomy's) and each active member's with the Broker's precedence (declared,
  the catalogue's rule, what the trap carried or was learned). While `priority_by` is NULL the case
  loop **raises** the priority when a worse alarm joins, never lowers it; a person or an agent that
  sets it owns it from then on. **The open, untaken cycle's take target follows the priority**:
  raised to critical after 30 minutes in the queue, a case is five minutes late, not on time for
  another ninety. A taken cycle keeps the priority it was taken under. A third clock, the handbook's
  **Time to Resolve/Restore** (Table 2: 4 h critical, 24 h major, 72 h minor), runs from the event
  to `validate` or `resolved` (`restored_at`, kept by a trigger on the status) and restarts if a
  case is taken back from `validate`.
- **Reason**: the owner's test: a link-down the Broker showed as critical opened a minor case — the
  case read `situation.severity`, which only autonomy writes, and was empty when the case opened —
  and raising it to critical left the take target at the minor's two hours. Raising only, never
  lowering, is so a clock is never relaxed after the fact.

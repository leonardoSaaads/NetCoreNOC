# 56. The three roles stay compiled in; only their *restriction* is data-driven

Release: v0.7.0

- **Decision**: no custom roles. (v0.7.0)
- **Reason**: the ceiling model draws its whole strength from the permission map being *code*,
  reviewed as code. A runtime-defined role has no compiled ceiling, so the first operand of the
  intersection would become attacker-influenced data and the guarantee would collapse into a
  validation check. The role ranking's total order is also assumed by field shaping and the UI
  affordance gate.

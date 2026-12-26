# 319. What v0.16.7 refuses, and what became drawable

Release: v0.16.7

- **Decision** (decision 8): four charts stay refused and one of v0.16.6's four **became partly
  drawable**; none of the four is drawn here.
- **Still refused, unchanged**: a **loss curve** (`challenger_run` holds no per-iteration trace —
  needs a table, so a pre-registration question first); a **residual distribution** (`0009`'s
  posture is no read of `shadow_opinion` below admin on any route, so it is a security decision
  before it is a chart); **per-fold results** (`evaluation_fold` stores membership, not results).
- **Newly named, still refused**: **severity over time** (#313) and **top elements over a window**
  — the latter is v0.16.6's fourth refusal and it is now exactly one route parameter away: `GROUP
  BY ne_id` over `alarm.first_seen` inside a window. It is not taken here because the same corpus
  measurement that refuses #313 refuses it: **1.14 seconds of alarm history**, so the window would
  be a control with one setting.
- **Measured**: the four v0.16.6 refusals were re-checked against the schema at `0016`, and three
  are unchanged. The fourth is blocked by data, not by schema.

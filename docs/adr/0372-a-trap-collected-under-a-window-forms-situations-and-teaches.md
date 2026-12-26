# 372. A trap collected under a window forms situations and teaches nothing

Release: v0.21.0

- **Three states, not two.** No window: collect, nothing else happens. Under a window with a rule
  that admits: collect, correlate, show — and **exclude from learning and from the dataset**. Under
  a window with no admitting rule: suppressed, ledger only.
- **Why the middle state exists.** The operator asked to see critical alarms during the work; they
  did not ask for the appliance to learn that a splice technician's traps co-occur. Maintenance
  traffic teaches affinities that are not the network's, and a model trained on them will group
  unrelated elements for the rest of its life.
- **`teaches` is the one new term on the hot path** — `not decision.under_window` — guarding three
  calls that already existed. `tests/test_architecture.py` pins it so the comment and the guards
  cannot drift apart.
- **The ordering defect this found.** `_seed_clear_pair` originally ran *after* the window check,
  so a suppressed `linkUp` was never recognised as the clear for a suppressed `linkDown` and two
  phantom alarms surfaced at window end. It now runs **before** the check and the comment says why;
  the ordering is load-bearing, not incidental.

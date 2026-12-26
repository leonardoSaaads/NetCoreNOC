# 254. The correlator creates `new`; the first operator gesture makes it `open`

Release: v0.16.0

- **Decision**: `create_situation` writes `status='new'`. A situation becomes `open` on the **first
  operator gesture that names it** — a verdict, a close that carries one, a move, a merge, an
  operator split, a manual clear or a rename. No timer, no member count, no age.
- **Reason**: `new` means *"nobody has looked at this"* and `open` means *"an operator is working
  it"*, which is what the three tabs are for. Every alternative criterion is a threshold — five
  members, ten minutes — that nothing in this repository has measured, and a threshold chosen to
  look reasonable is the placeholder rule (#219) wearing a number.
- **Trade-off**: on a busy appliance almost every situation is `new` and the `Open` tab is small.
  That is the true statement about a NOC that has not triaged, and a tab that filled itself would
  be reporting the passage of time as operator attention.
- **Consequence, declared**: `stats.open_situations` now counts `status IN ('new','open')` — the
  live population, which is what the number has always meant. Counting `open` alone would have
  reported zero on a working appliance the moment this release shipped. Every other reader of
  `status='open'` (the idle sweep, engine-state reload, scope resolution) is widened the same way
  and for the same reason.
- **Measured** (Phase 2): the eval corpus forms 41 situations under the census's replay, and the
  count of each `status` after the replay, after one verdict, and after the idle sweep is asserted
  by `test_store.py::test_the_three_states_are_each_reachable_and_each_reached_once`.

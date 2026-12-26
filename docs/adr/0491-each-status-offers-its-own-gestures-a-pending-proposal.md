# 491. Each status offers its own gestures; a pending proposal is answered, never promoted

Release: v0.31.0

- **Context**: an operator accepted a Pending situation's proposal to join an Open one by pressing
  *Confirm grouping* on its card; that promoted it, and a second Open situation stood beside the one
  the alarms belonged to. *Confirm grouping* also showed on Open situations — after a merge, and
  after *Clear all active* — though Open means confirmed, and *Close situation* duplicated what
  *Clear all active* already does.
- **Decision** (`store/situations.py`): `promote` and `feedback` have one edge, `new → open`; the
  promote UPDATE holds `status = 'new'`. A pending situation is answered only by Accept or Reject on
  its proposal (`card.js`), which joins the Open one.
- **Decision** (`views/parts/decide.js`, `judge.js`): the bar is the status's — New: Confirm, merge,
  move; Open: Start working this, merge, move; Pending and Resolved: nothing of the bar. No Confirm
  on Open whatever the history, and no Close: clearing the alarms resolves the situation.
- **Decision** (`views/parts/nocstart.js`, `store/noc_overview.noc_any_case`): the NOC Overview's
  three set-up panels go once the first case reaches the NOC, as well as when every step is done.
- **Reason**: one meaning per state; a gesture the state cannot use is not offered.

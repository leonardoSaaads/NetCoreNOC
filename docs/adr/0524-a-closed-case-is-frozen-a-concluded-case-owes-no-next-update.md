# 524. A closed case is frozen; a concluded case owes no next update

Release: v0.31.0

- **Context**: a closed case still took feed posts and its customer update could still be sent,
  so a record a customer may already have read could grow after the fact; and a resolved case's
  "Next update" milestone showed "—" as if the promise had lapsed.
- **Decision (frozen)**: every act on a closed case — a post, an email, the customer update,
  routing, a climb, a command naming it — is a 409 (`cases.ensure_not_frozen`); the case view
  says `frozen`, offers no action and nothing to post, and the console shows a lock line instead
  of a composer. Migration 0052 is the floor under that: the row is not updated and its feed,
  summaries and queue cycles take no new row. Closing writes its last event before the row
  freezes. Kept in the database as it was; deleting stays the retention's and a customer's end.
- **Decision (next update)**: once a case is in validate, resolved or closed, `kpi.cadence` says
  `concluded`: the milestone reads met ("No further update is owed") and is never overdue.

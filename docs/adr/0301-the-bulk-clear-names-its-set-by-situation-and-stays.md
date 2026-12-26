# 301. The bulk clear names its set by situation, and stays in the alarm namespace

Release: v0.16.5

- **Decision**: `POST /api/alarms/clear` taking `{situation_id, only_ids?}`. It clears every active
  member of that situation the caller can see, writes one `alarm.clear` row per alarm exactly as
  the single-alarm route does, and one `alarm.clear_all` row for the batch.
- **Why not a list of alarm ids**: it would be an **existence oracle**. A scoped editor could post
  ids they cannot see and read the answer off the count. Deriving the set from
  `situation_members` minus `hidden_member_ids` means the route can only ever act on — or count —
  rows the caller was already served. `only_ids` **intersects** and can never widen.
- **Why not `/api/situations/{sid}/clear`**: `annotate.clear_alarm` already states the rule — a
  clear is a fact about an *alarm's lifecycle*, and the correlation namespace would express, as a
  URL, the misreading `PREREGISTRATION-0.16.0.md` §1 exists to prevent. Bulk does not change what
  the gesture means, so it does not get to change where it lives.
- **Same capability, `alarm.clear`**: a second one would let an operator hold one and not the other
  over an act with one meaning. `manual_clear` stays outside `ASSERTING_KINDS`, so no number of
  these reaches a training row.
- **Measured**: the largest corpus situation holds **1 051** members; the client loop this replaces
  would have been 1 051 requests and 1 051 transactions, with no defined state on a partial failure.

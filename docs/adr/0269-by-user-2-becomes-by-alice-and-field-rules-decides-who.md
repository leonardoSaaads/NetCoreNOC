# 269. `by user:2` becomes `by alice`, and `FIELD_RULES` decides who is told

Release: v0.16.1

- **Decision**: `situation_events` returns `actor_name` beside `actor` — the username if that
  account still exists, `NULL` if it does not or if the actor was a service token. `actor` is
  unchanged and remains the record. The name carries a `FIELD_RULES` entry at `editor`, so a viewer
  receives the reference.
- **Reason**: the reference is correct, unforgeable and useless to a human reading their own work
  (v0.16.1 brief §5). Resolving it raises two questions and both are answered rather than avoided:
  a **deleted account** falls back to the reference and never to an invented name — `0011`'s rule
  that unknown is not a value you may fill in, applied to a person — and **who may read it** is
  decided by the one module that owns field-level authorization, not by a condition in a query.
- **Why `editor` and not `admin`**: an editor is who makes gestures and reads their own history,
  which is the entire reason the name exists. `admin` would have resolved the question by deleting
  it.
- **Why dropped rather than coarsened**: half a username is not a weaker fact, it is a puzzle. The
  reference is already beside it and is a complete answer to *who*.
- **Trade-off accepted**: an editor learns the usernames of other operators who have acted on
  situations they can see. That is narrower than the roster (`GET /api/users` stays admin-only) and
  is the minimum an incident history has to disclose to be an incident history.

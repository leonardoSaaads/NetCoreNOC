# 111. Retention is persisted as one JSON value, not four keys

Release: v0.8.1

- **Decision**: one key holding the whole policy. (v0.8.1)
- **Reason**: the four values are **one policy with an invariant between them**. Per-key storage
  forces a choice, when one is unreadable, between mixing stored and default values — which can
  synthesise a policy **no operator ever set**, possibly one that deletes more than either — or
  discarding three valid values for one bad one. One key makes the unit of parsing the unit of
  policy.

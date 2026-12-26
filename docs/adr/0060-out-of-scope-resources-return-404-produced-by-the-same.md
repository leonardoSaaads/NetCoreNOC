# 60. Out-of-scope resources return **404**, produced by the same lookup that would find them

Release: v0.7.0

- **Decision**: the scope is a predicate *inside* the read, not a pre-check in front of it. (v0.7.0)
- **Reason**: 403 is an existence oracle. A separate pre-check is a **second decision site** that
  can drift from the query it guards, silently and one-directionally. As a predicate inside the
  read, *out of scope* and *absent* are indistinguishable by construction — including in timing,
  because it is the same query.

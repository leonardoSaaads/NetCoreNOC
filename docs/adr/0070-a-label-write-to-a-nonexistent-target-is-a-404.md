# 70. A label write to a nonexistent target is a 404, and the affected tests are repaired, not weakened

Release: v0.7.1

- **Decision**: 404, plus an orphan cleanup; the three tests it broke are repaired by **giving them
  a real device**. (v0.7.1, F37)
- **Reason**: 404 is the only status keeping *does not exist* and *not yours* indistinguishable — a
  400 would be an existence oracle re-introduced by the fix for a different finding. The project
  rule is *"the change is the path only, never an assertion"*; this is an explicit exception,
  recorded because a test change inside a security patch must not pass unremarked.

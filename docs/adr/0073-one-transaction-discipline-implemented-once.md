# 73. One transaction discipline, implemented once

Release: v0.7.1

- **Decision**: one helper beside the perimeter closures, with the engine's internal commit removed
  so the API owns the boundary. (v0.7.1, F39)
- **Reason**: twenty copies of a commit-and-rollback block is twenty chances to forget, and the one
  forgotten is invisible until exploited. Middleware cannot work: by the time it sees the exception
  the lock is released and another caller may have committed. Removing the engine's commit makes
  feedback a single transaction in the order mutate → audit → commit.

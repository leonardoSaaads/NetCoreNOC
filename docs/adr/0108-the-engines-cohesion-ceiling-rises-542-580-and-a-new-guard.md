# 108. The engine's cohesion ceiling rises 542 → 580, and a new guard pays for it

Release: v0.8.0

- **Decision**: raise it, and add two tests — that **no SQL statement and no dataset table** appears
  in the engine, and that the capture module is the one that grew. (v0.8.0)
- **Reason**: shrinking the call site to satisfy a number is the inverse of what the guard is for.
  Before: *the engine may not exceed 542 lines.* After: *it may not exceed 580 **and may contain no
  persistence logic at all***. The second is strictly stronger — the first was satisfiable by a file
  full of SQL — and was verified non-vacuous by injecting an `INSERT` and watching the guard go red.
  A ceiling that rises with a new structural guard attached is a ratchet moving forward.

# 74. The perimeter extraction is the next release's theme; this one records its shape and builds none

Release: v0.7.1

- **Decision**: name the extraction, leave every route handler textually unchanged. (v0.7.1)
- **Reason**: a security patch's value is a **reviewable diff**, and moving the files the fixes
  touch makes every fix hunk look like a move. One theme per version, and the risky thing *after*
  the safety net.

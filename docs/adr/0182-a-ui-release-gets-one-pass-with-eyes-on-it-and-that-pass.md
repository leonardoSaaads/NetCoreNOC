# 182. A UI release gets one pass with eyes on it, and that pass is not automated

Release: v0.13.0

- **What happened**: with all 1428 tests green, a real-browser pass found **six defects on screen**
  — five template whitespace collapses and one blank cell in the table whose entire purpose is to
  explain why a setting has the value it has. **The harness dumps an identical, correct tree in all
  six cases.**
- **The class**: *the harness cannot see whitespace, and it cannot see emptiness.* Both are
  properties of what is **painted**; a test reading `textContent` reads what was **written**.
- **Decision**: a release that changes the UI gets **one pass in a real browser before it ships**,
  recorded with what was driven **and what was not**. Explicitly not in `make qa`, not in CI; the
  driver lives outside the repository. (v0.13.0)
- **Reason**: a browser in the test suite is a build-adjacent dependency principle 6 forbids, and it
  is the wrong instrument — what caught these six was *reading the screen*, and an automated pass
  asserts only what someone already thought to assert.

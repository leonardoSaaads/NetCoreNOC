# 355. The loss curve is recorded, so the screen that said it could not be drawn goes

Release: v0.19.0

- **What was there**: the Judge screen carried a heading reading *"Not drawn, because nothing
  measures it"* over a paragraph explaining that `challenger_run` keeps `iterations` as a count and
  no per-iteration trace. True, and an answer to the wrong question.
- **What replaced it**: `training.fit` records `log_loss` every `_TRACE_STRIDE` iterations plus a
  final point at the coefficients that were kept, migration `0017` stores it, and the Overview
  draws it. On a separable fixture the curve runs 0.693 — `ln 2`, the coin-flip baseline — down to
  0.061 over 21 points, monotonically.
- **The stride is why it is affordable**: `log_loss` is a second pass over every training row, so
  recording it each iteration would double a fit. `TRACE_POINTS` points regardless of
  `ITERATIONS` bounds the extra work, and the stride is arithmetic on two constants, so two runs
  still produce byte-identical coefficients **and** byte-identical traces. Determinism is the
  property this module is built around and a diagnostic does not get to spend it.
- **Old rows are `NULL`, not back-filled.** Those fits happened and nobody recorded their
  intermediate states; inventing a curve for them would be inventing the release's own evidence.

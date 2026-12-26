# 164. The magnitude bound is 25.0, and here is the arithmetic that chose it

Release: v0.11.0

- **The arithmetic, computed rather than recalled**: every feature lives in a range of width at most
  1, so a coefficient of magnitude `c` moves the logit by at most `c`. At `|z| ≈ 9.2` the
  probability is within `1e-4` of its limit and the slope has fallen three orders of magnitude — one
  feature moving across its full range has taken the decision from *certain* to *certain the other
  way*. **That is where a term stops meaning *this much evidence* and starts meaning *this is a
  switch*.**
- **Decision**: 25.0. (v0.11.0)
- **Reason**: a bound at the floating-point limit refuses nothing a fit would plausibly produce. A
  tight bound is worse: a genuinely strong learned effect *should* saturate, and refusing it would
  encode a prior about the network this project has not measured. What 25.0 refuses is the
  **runaway** regime — unpenalised logistic regression on separable data has no finite solution, so
  a diverged fit does not arrive at 30, it arrives at 400.

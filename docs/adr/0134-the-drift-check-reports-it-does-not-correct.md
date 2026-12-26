# 134. The drift check reports; it does not correct

Release: v0.9.2

- **Decision**: report the stored value, the recomputed value and the difference. (v0.9.2)
- **Reason**: a disagreement means a **write path is broken**, and correcting it destroys the
  evidence of that. The counterfactual settles it: had this existed a release earlier as a
  corrector, F46 would have been *invisible* — every hostile row quietly repaired, the reports
  looking right, the write path staying broken indefinitely.

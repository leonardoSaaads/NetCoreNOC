# 150. `shadow_eval.py` is split on the admission seam, not at the line counter

Release: v0.10.0

- **Decision**: a new module carrying admission and its verdict. (v0.10.0)
- **Reason**: it is the seam that already existed. One module answers *how good is this model*;
  admission answers *is it allowed to be measured at all* — asked **first**, with a different
  consequence: a model that fails admission does not get a bad score, it gets **no score**.

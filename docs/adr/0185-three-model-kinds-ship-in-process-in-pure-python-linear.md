# 185. Three model kinds ship in process, in pure Python; linear regression is refused

Release: v0.14.0

- **Decision**: `tree`, `forest` and `gradient_boosting`. (v0.14.0)
- **Reason**: one tree alone would leave the interesting half of #183's claim untested — the point
  is that an *ensemble* needs no cartridge, and a single tree exercises neither the ensemble path,
  nor the seed, nor the shrinkage.

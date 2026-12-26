# 438. XGBoost and k-nearest neighbours join the league, written here

Release: v0.29.0

- **Context**: the maintainer asked for both, without external libraries, and for the search
  spaces to be reviewed against overfitting before a longer training.
- **Decision**: `xgboost` (`model/xgb_fit.py`) is the algorithm, not a rename of boosted trees:
  second-order statistics, split gain `G²/(H+λ)` after an L1 soft threshold, `min_child_weight`,
  bottom-up `gamma` pruning, `max_delta_step` before shrinkage, row and by-tree/level/node column
  sampling, histogram bins and early stopping on validation; it is served as a `trees/1` document
  with method `xgboost`, so its explanation is the trees' exact Shapley values. `knn`
  (`model/knn.py`, format `netcorenoc.knn/1`) standardises each kept feature, scales it by its
  importance (η², features under 2 % dropped), votes over class-separate weighted k-means++
  prototypes with smoothed rates, and takes *k* from a validation curve; its explanation is a
  deterministic permutation estimate labelled `shapley-sampled` — the one estimate in the project,
  and it says so. The search caps k-NN at 384 prototypes and XGBoost at 300 rounds (η ≥ 0.05) so
  each stays inside the 150 µs scoring budget with room for a slower appliance.
  Spaces were narrowed where v0.27.0's trials showed overfitting (learning rates ≤ 0.2–0.3,
  `min_leaf`/`min_hessian` floors, subsampling ≥ 0.5) and trials roughly doubled.

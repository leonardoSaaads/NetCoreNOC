# 424. The league: five model families over one feature vector, all data

Release: v0.27.0

- **Decision**: the package ships `engine/model/league/`: one document and one manifest per member,
  and a shared benchmark of generated test pairs.

  | kind | what it is | document |
  |---|---|---|
  | `gam` | explainable boosting (GA²M, #407) | `netcorenoc.gam/1` |
  | `boosted_trees` | Newton-boosted regression trees | `netcorenoc.trees/1` |
  | `random_forest` | bagged Gini trees, mean leaf log-odds | `netcorenoc.trees/1` |
  | `decision_tree` | one Gini tree, m-estimate leaves | `netcorenoc.trees/1` |
  | `logistic_regression` | L2 logistic regression, `log1p` on counts | `netcorenoc.linear/1` |

  All five read the same v2 feature vector, kept by the same ablation, trained on the same rows,
  tuned on the same validation streams, measured on the same test streams — so the league compares
  estimators, not inputs.
- **Data, never code (#405, kept)**: each document is JSON with exact keys, validated before a
  scorer exists. A trees document is refused for a child that does not point forward, a node with
  no parent or two, depth over 14, more than 2 047 nodes per tree or 120 000 in all, a leaf beyond
  ±25, a feature this build does not serve, or a threshold its logit cannot cross. The manifest's
  SHA-256 and declared kind are checked; a member that fails is refused **alone**, with its reason
  and no path.
- **Explanations stay exact**: a tree ensemble's per-feature contribution is the **interventional
  Shapley value against one reference pair** (the training median), computed exactly in time linear
  in the tree (the one-background-sample case of TreeSHAP, Lundberg et al. 2020). Checked against
  brute-force enumeration in `test_league.py`. The v0.14.0 tree kinds' 2^F enumeration could not
  scale past three features; this can, and it is built only for the links the correlator keeps.
- **Fitting is pure Python** (`trees_fit`, `trees_grow`, `linear_fit`): histogram splits with the
  sibling-subtraction trick, deterministic from the seed, no new runtime dependency.
- **Search**: every member goes through the same random search with successive halving
  (`eval/synth/tuning.py`), every trial recorded — the search charts on the Judge screen compare
  like with like.
- **The v0.14.0 kinds** (`tree`, `forest`, `gradient_boosting`, `logistic` over three features)
  and the promotion path built on them stay, unchanged, as the legacy record folded at the bottom
  of the Judge screen. Retiring them is a separate release's work.

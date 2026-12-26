# 413. Hyperparameter search in the product, without a library

Release: v0.26.0

- **Decision**: `engine/model/search.py` — random search (Bergstra & Bengio, JMLR 2012) over a
  bounded space, successive halving on validation log loss (Jamieson & Talwalkar, AISTATS 2016;
  the Hyperband bracket of Li et al., JMLR 2018), seeded (trial *k*'s parameters are a pure
  function of the seed), resumable (it continues from the trials it is handed), bounded (trials,
  rounds, wall clock), one record per trial. Importance is Spearman ρ² on the first rung — stated
  as such on screen, not fANOVA.
- **In the product**: Settings → Search sets the budget; `POST /api/search` starts, `/stop` stops.
  The fit runs in a **separate process** (spawn), so pure-Python arithmetic never holds the event
  loop's GIL; the maintenance tick moves rows in and trials out in short transactions. The result
  is a registered site model that decides nothing until judged `BETTER` and chosen (#405, #411).

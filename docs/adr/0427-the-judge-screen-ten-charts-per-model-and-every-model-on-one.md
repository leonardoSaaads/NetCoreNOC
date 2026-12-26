# 427. The Judge screen: ten charts per model, and every model on one axis

Release: v0.27.0

- **Decision**: the Judge screen leads with who decides and why, the two loops in plain words, and
  the league table; then either **every model on shared axes** (performance, corpus F1,
  optimisation history, ROC, precision–recall, reliability, mean |residual|, training time ×
  performance, scoring cost) or **one model's ten charts**, in the maintainer's order:
  validation score × hyperparameter, train × validation curve, model performance, hyperparameter
  importance, optimisation history, confusion matrix, ROC / precision–recall, prediction vs actual,
  residual distribution, training time × performance.
- **Two of the ten are regression charts and these models are classifiers.** They are drawn in the
  form that means the same thing for a probability, and the captions say so: *prediction vs actual*
  is the **reliability curve**; the *residual* is ``y − p``, drawn as its distribution per true
  class (`report.residuals`, new in the manifest).
- **Overlays only where fair**: every model shares the training rows, the validation streams and
  the test pairs, so ROC, precision–recall, reliability and the search's best-so-far validation loss
  overlay. A hyperparameter's axis and the train × validation curve (rounds, trees, depth,
  iterations) do not, and stay per model.
- **Each block names its dataset** — generated, site or live — as since #414; one colour per model
  on every chart, and its name in every legend.

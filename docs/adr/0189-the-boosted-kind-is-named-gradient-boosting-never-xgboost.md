# 189. The boosted kind is named `gradient_boosting`, never `xgboost`

Release: v0.14.0

- **Decision**: `gradient_boosting`. (v0.14.0)
- **Reason**: XGBoost is a **specific algorithm** and also a project name; what ships is first-order
  boosting with squared loss and constant shrinkage. A row whose kind read `xgboost` would put a
  false claim in the model registry and, through the promotion action, in the **audit log** — whose
  entire value is that what it says happened, happened. A naming convenience is not worth spending
  that.

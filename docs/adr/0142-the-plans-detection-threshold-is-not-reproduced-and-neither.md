# 142. The plan's detection threshold is not reproduced, and neither side is adjusted

Release: v0.10.0

- **Decision**: record the disagreement, adjust neither. (v0.10.0)
- **Reason**: fitting the closed form to the table is the same error as fitting a model to a test
  set, one level down, and would destroy the form's only value — that it was derived independently.
  The plan is hash-guarded so it could not be edited in any case, and **that constraint is the
  mechanism working rather than an obstacle**.

# 186. `LinkScore` gains `basis` and `base_value`: a minor contract bump

Release: v0.14.0

- **Decision**: two optional, defaulted fields. (v0.14.0)
- **Reason**: writing a Shapley value into a field called `weight` is a lie in the field's own name,
  and synthesising one is worse — a *plausible* number nobody can detect as wrong. Changing the
  field's type is a **major** bump under #49. Two optional fields make *"does `weight` mean anything
  here?"* a question the data answers rather than a convention a reader has to know.

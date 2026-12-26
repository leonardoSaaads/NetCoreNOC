# 149. The isolation guard forbids reaching the membership, not importing the module

Release: v0.10.0

- **The first version failed, and the failure was correct.** Every holdout number printed must carry
  its query count, so the report must reach the seal's *state*; forbidding the import would have
  moved the query count out of the report — a weaker outcome wearing a stronger rule.
- **Decision**: the estimator may not import the module at all, and **exactly one function in the
  package may call the one expression that returns the membership**, asserted by AST. (v0.10.0)
- **Reason**: the summary object *cannot* carry the membership. The report therefore holds the
  module, prints the count, and still has no way to obtain the ids — **stronger than an import
  ban**, because it constrains what can be *obtained* rather than what can be *named*. A third
  guard's first draft counted the module's own **docstring** as a read; a scan that cannot tell
  prose from SQL reports the module that is correct.

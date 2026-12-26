# 168. The characterisation boundary: invariants only, and the text guard is kept beside the behavioural one

Release: v0.12.0

- **Decision**: capture five properties a replacement must honour, and no layout assertion; keep the
  older text guard beside the new behavioural one. (v0.12.0)
- **Reason**: a test asserting a CSS class describes what is about to be deleted, and would have to
  be *edited* during the rewrite — when a guard is least trustworthy. The behavioural guard is
  **stronger** (it cannot pass by matching nothing) but **skippable**, because it needs Node;
  deleting the text guard would mean that on a machine without Node the capability map has no guard
  at all. They fail for different reasons, which is the reason to keep both.

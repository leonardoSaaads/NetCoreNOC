# 187. Every kind owns its degeneracy rules; the dispatch module owns the bounds

Release: v0.14.0

- **Decision**: rules beside their model, bounds passed in as arguments. (v0.14.0)
- **Reason**: keeping every rule in the dispatch module recreates the problem one file over. Moving
  them keeps the validation entry point the **single validation point** — a rule is unreachable
  except through it, which is the property that mattered, and it was never *"the rules are textually
  inside that function"*.

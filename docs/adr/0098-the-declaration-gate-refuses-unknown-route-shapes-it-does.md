# 98. The declaration gate refuses unknown route shapes; it does not learn to walk them

Release: v0.7.5

- **Decision**: an exact-type allowlist of the two known shapes; anything else raises, naming its
  module and class. (v0.7.5)
- **Reason**: teaching the gate to walk new shapes rebuilds the defect one level down — every
  attribute it needs is an undocumented framework internal, so the guard's correctness would again
  rest on a dependency's private representation. A fix written to the reported mechanism would have
  left four shapes open. Refusing needs to know nothing about what the new object *is*; exact-type
  rather than `isinstance`, which would admit any future subclass unexamined.

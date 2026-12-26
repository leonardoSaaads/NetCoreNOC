# 96. `rbac/` re-exports by identity, not by equality

Release: v0.7.4

- **Decision**: assert identity for eight tables, plus a second test that no other module under the
  package binds those names. (v0.7.4)
- **Reason**: equality is not the property that matters; *identity* is. Only one object can be the
  authority, and only an identity assertion says so. Both tests were **shown to fail against a
  deliberately-copying `__init__.py`** before being accepted — a guard installed green has not been
  shown to work.

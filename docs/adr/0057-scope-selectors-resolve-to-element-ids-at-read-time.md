# 57. Scope selectors resolve to element ids at read time, and the scope is a union of two layers

Release: v0.7.0

- **Decision**: store selectors, resolve them on every request; the two layers union. (v0.7.0)
- **Reason**: the appliance *discovers* elements continuously — that is the product — so resolving
  at write time would make an element that first reports after the policy was written invisible to a
  scope whose CIDR plainly covers it, and the failure would look like a correlation bug. They union
  because each is independently a restriction, and a per-principal scope is meant to *add* a named
  exception, which an intersection makes inexpressible.

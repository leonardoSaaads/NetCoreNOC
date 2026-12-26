# 178. The hardening-only class is enforced where a write path exists, and named where none does

Release: v0.13.0

- **What measurement changed**: **most hardening-only values have no write path at all** — they are
  module constants nothing in the API can set. The scorer's degeneracy bounds are the exception.
- **Decision**: enforce where a write path exists; render the rest as facts with the reason.
  (v0.13.0)
- **Reason**: persisting the sufficiency floors changes the promotion gate's inputs — evidence-chain
  work needing a route, a capability and an audit decision a UI release has no reason to add. A
  control that *appears* to harden the appliance and does nothing is the empty placeholder in its
  most damaging form.

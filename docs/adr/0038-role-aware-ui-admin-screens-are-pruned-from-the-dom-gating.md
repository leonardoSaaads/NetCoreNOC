# 38. Role-aware UI: admin screens are pruned from the DOM, gating verified statically

Release: v0.1.0 – v0.4.0

- **Decision**: remove every panel whose role the caller lacks; verify by static analysis rather
  than a browser. (v0.4.0)
- **Reason**: a browser dependency for a P1 concern was outside the dev whitelist, and the
  security-relevant properties are assertable without one. **Superseded in v0.12.0 by #167.**

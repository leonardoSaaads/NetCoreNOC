# 21. SNMPv1 `ne.ip` is the UDP source, not the trap's agent-address

Release: v0.1.0 – v0.4.0

- **Decision**: identity is the UDP source; `agent-addr` stays visible as a varbind and is never
  trusted as identity. (v0.3.0)
- **Reason**: the UDP source is the same identity v2c uses and is not spoofable at the application
  layer. Security-relevant ambiguity resolves toward the stricter option.

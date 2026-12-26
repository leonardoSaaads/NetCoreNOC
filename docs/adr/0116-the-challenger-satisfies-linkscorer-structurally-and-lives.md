# 116. The challenger satisfies `LinkScorer` structurally, and lives in its own module

Release: v0.9.0

- **Decision**: a new module implementing the protocol; the default scorer gains nothing. (v0.9.0)
- **Reason**: subclassing inherits five parameters the challenger does not have and an arithmetic it
  must not reproduce; a registry is the plugin surface specified for a later release and would
  destroy what v0.6.0 paid for — that a second implementation needs **no edit to the package**.
  Implementing the protocol gets explainability, the fail-safe wrapper and a future pointer-move
  promotion for free rather than by promise.

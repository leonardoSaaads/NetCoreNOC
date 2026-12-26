# 92. The layer rule gets a test, seven releases after it got a paragraph

Release: v0.7.3

- **Decision**: parse every module's imports and enforce the map, with the exemption list **empty**.
  (v0.7.3)
- **Reason**: a rule with no test is a rule that gets noticed two releases late — which is exactly
  what happened. The exemption list exists so a future upward import is a *visible, arguable diff*
  rather than a silent regression, and it is empty on arrival, which is the only state that makes
  the guard mean what it says.

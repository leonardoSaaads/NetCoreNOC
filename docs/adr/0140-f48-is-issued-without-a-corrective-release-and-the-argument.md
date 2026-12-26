# 140. F48 is issued without a corrective release, and the argument is written down

Release: v0.10.0

- **Decision**: issue the finding; cut no patch release. (v0.10.0)
- **Reason**: **F48 requires no production change** — the shipped code carries the predicate
  everywhere and every number is correct; what is missing is a *demonstration*, not a *fix*. A
  release exists so an operator can *obtain* something, and there is nothing here to obtain. Cutting
  one would ship an unchanged appliance under a new number and devalue the four insertions that
  carried a repair.

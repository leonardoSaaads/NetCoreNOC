# 192. The feature vocabulary moves out of `challenger.py` into the contract

Release: v0.14.0

- **Decision**: move the three names; re-export them. (v0.14.0)
- **Reason**: the guard exists to keep a **shadow model** off the champion path, and it fired on a
  module that wanted two constants and a pure function. Widening its allowlist would say
  *"attribution is part of shadow mode"*, which is false, and a guard whose allowlist grows whenever
  it inconveniences someone stops meaning anything. **These names were never the challenger's**, so
  the move makes the guard *stronger* rather than wider.

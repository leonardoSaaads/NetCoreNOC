# 86. `audit_row` is reached through the context, to keep `mypy --strict` checking it

Release: v0.7.2

- **Decision**: bind it through the perimeter object rather than as a bare callable. (v0.7.2)
- **Reason**: a bare callable silently stops the type checker verifying the arguments at all
  twenty-five audit call sites — in the one helper where a wrong keyword is least acceptable, since
  it writes the attribution trail. A release claiming to change nothing must not quietly delete type
  coverage.

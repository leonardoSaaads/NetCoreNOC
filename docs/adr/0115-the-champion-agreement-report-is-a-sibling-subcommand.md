# 115. The champion-agreement report is a sibling subcommand, not a section of the bias report

Release: v0.9.0

- **Decision**: its own subcommand and its own frozen expectation. (v0.9.0)
- **Reason**: the bias report is compared **byte-for-byte** against a frozen fixture, so adding a
  section would re-cut *both* fixtures on every future change to *either* and couple two independent
  gates into one. They answer different questions — the whole dataset versus the *labelled* subset —
  and a gate should go red for one reason. A route is refused because it would add HTTP surface to a
  scope bypass and could never be a byte-for-byte gate.

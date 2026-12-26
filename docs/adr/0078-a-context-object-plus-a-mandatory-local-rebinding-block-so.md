# 78. A context object plus a mandatory local-rebinding block, so handler text never changes

Release: v0.7.2

- **Decision**: fifteen fields, confirmed empirically from the closure dependency graph, and the
  rebinding block is **mandatory** rather than stylistic. (v0.7.2)
- **Reason**: attribute access at each call site is tidier and the wrong trade — it edits all forty
  handlers, so the hash table proves nothing and *"behaviour did not move"* becomes an assertion
  instead of a measurement. With the block the diff of a 1 752-line split is *entirely* moves, and
  the linter catches a name bound but unused so it cannot rot.

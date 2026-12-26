# 211. The behaviour-identity harness records 90 routes against four principals, and pins the bytes

Release: v0.15.1

- **Decision**: `tests/behaviour_identity.py`, driven by `tests/test_behaviour_identity.py`. It seeds
  one database per principal from `eval/corpus/fiber_cut.json` through the real ingest path at a
  fixed epoch, drives every route the app registers in registration order — reads and writes, the
  static surface included — as anonymous, viewer, editor and admin, and emits one canonical document
  whose SHA-256 is the gate figure. (v0.15.1)
- **Reason**: in a release that is entirely moves, *"the tests pass"* is weaker than *"the HTTP
  surface is unchanged"*, because the assertions were written against the code that produces the
  shape. A role is included because a principal that renders differently is a behaviour.
- **Canonicalisation is an enumerated substitution list, never a pattern**: an over-broad one
  passes the diff by deleting the evidence. Completeness is asserted by two runs in separate
  processes; the ability to fail, by a deliberate response change.

# 368. Rules of different kinds are ANDed; rules of the same kind are ORed

Release: v0.21.0

- **D4's default is nothing**: a target under a window with no rule on it collects no trap at all.
  Rules are the exceptions an operator writes, in three kinds — severity, OID subtree, time slot.
- **The maintainer's own example settles the composition.** *"On host B, collect traps only from
  11:15 to 11:20, and only OIDs under `1.3.6.1.4.1.2011.5.25.31.1.1.1.1`."* A trap at 11:17 on an
  unrelated OID must not pass, so slot and subtree **intersect**. Two subtrees on the same target
  are plainly a **union**, because the operator wrote the second one in order to admit more.
- **One sentence, in one place** (`engine/mw/rules.py`), because a composition rule restated per
  kind is a composition rule that will differ per kind within two releases.
- The example is the acceptance test, end to end, in
  `tests/test_maintenance_window.py::test_the_maintainers_example_end_to_end`.

# 385. The Trap catalogue: rules on an OID or a branch, resolved at read time

Release: v0.22.0

- **Items 16-18.** The classes screen was an unbounded list of OIDs an operator could name one at a time after
  traps arrived. It is now a catalogue: search, a branch browser, a table showing which rule wins
  for each class, and an import.
- **`class_rule` (migration 0023)**: `(oid, subtree, name, severity, vendor, source)`, unique per
  `(oid, subtree, source)`, `source` in `declared | imported`.
- **Precedence**, decided in `Catalogue.resolve`, independently for the name and the severity:
  1. the per-class declaration (`label`);
  2. rules matching the OID, most specific first — exact, then the deepest subtree, then shallower;
     at the same node `declared` before `imported`;
  3. what the appliance knows untold — a standard trap's name, the severity the trap carried or
     learned;
  4. nothing: **unplaced**, which stays a visible state.
- **Resolution is read time.** A rule changes what a class is called and how it is graded on
  screen. It never rewrites an alarm, a grouping, a maintenance-window collection or any
  `dataset_*` row: **imported data is not evidence**, and
  `tests/test_catalogue.py::test_an_imported_rule_never_reaches_evidence` counts them.
- **Import** (`POST /api/catalogue/import`): CSV or text with a header naming `trap_oid`, delimiter
  sniffed from `, ; tab`, parsed by the standard `csv` module — **no MIB compiler, no dependency**.
  Bounded (256 KiB checked before the body is read, then while streaming; 5 000 rows; 2 s), every
  row validated with line, field and rule, **all-or-nothing**, idempotent per OID, audited with the
  file's digest, and undone in one step (`DELETE /api/catalogue/imported`) that leaves declared rules
  standing. Capabilities `catalogue.write` and `catalogue.import` are separate (editor), so a
  deployment can grant the form without the bulk path.

# 323. `docs/` gains a reader's first page and keeps the process record where it is

Release: v0.17.0

- **Decision** (decision 4): `docs/README.md` becomes the reader's entry point and states, in its
  first lines, which files are documentation and which two are append-only process record.
  `DECISIONS.md` and `findings.md` do not move.
- **Reason**: measured, **51 % of `docs/` is process record** — `DECISIONS.md` 3 594 lines and
  `findings.md` 1 780 of 10 598 — and both sit at the same level as `install.md` and `operate.md`,
  so a newcomer opening `docs/` cannot tell the two registers apart. The cost is a reader who starts
  in a 3 594-line append-only log looking for how to install the thing.
- **Trade-off accepted**: moving them into `docs/record/` would be the tidier tree and is refused on
  one measurement: **98+ docstrings in `src/` cite ADR numbers** and `docs/adr/DECISIONS.md` is named
  as text in 20 files. The gain is alphabetical; the cost is every citation in the tree.
- **Measured**: 29 files, 10 598 lines, three subdirectories; `adr/` + `findings.md` = 5 374 lines.

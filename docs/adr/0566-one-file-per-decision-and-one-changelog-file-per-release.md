# 566. One file per decision, and one changelog file per minor version

Release: v0.31.0

- **Context**: `DECISIONS.md` had reached 9,886 lines and `CHANGELOG.md` 4,043, of which 1,304 were the
  unreleased section. At 778 KB the log was past the 512 KB GitHub renders, two branches that each added
  a decision always conflicted at the end of the file, and a link to a decision landed on line 1.
- **Decision**: a decision is `docs/adr/NNNN-its-title.md` — `# N. Title`, `Release:`, the entry — and
  `docs/adr/INDEX.md` lists them by release, written by `make adr-index`. The numbers did not change,
  so `#N`, `ADR #N` and `DECISIONS #N`, cited some 1,500 times, name the file that starts with them.
  `CHANGELOG.md` summarises the newest release; each version in full is in `docs/changelog/`.
- **Measured**: 516 entries; their 8,244 non-blank lines are the same, in the same order, before and
  after, and so are the changelog's 3,348.
- **Guard**: `tests/repo/test_documentation.py` refuses a file whose name and number disagree, a number
  used twice, and an index that is not what the files say.
- **Rejected**: a folder per release — a decision's address would need its release as well as its
  number — and keeping `DECISIONS.md` as a stub: git has it at `53400aa`.

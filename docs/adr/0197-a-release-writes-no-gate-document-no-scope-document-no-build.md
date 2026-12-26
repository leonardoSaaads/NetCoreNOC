# 197. A release writes no gate document, no scope document, no build report and no security review

Release: v0.15.0

*Ten entries, and every one of them changes a rule this project had written down as permanent. They
are here rather than in a gate document because #197 is the entry that abolishes gate documents.
From this release an entry is about six lines: decision, reason, release.*

- **Measured**: v0.14.0 alone produced 3 638 lines of record — 2 579 of gates across eight files,
  plus a scope document, a build report, a security review and a pre-registration. Fourteen releases
  of that is the 58 000 lines this release deletes. Without a change of convention the pile is back
  in four releases.
- **Decision**: findings go to `docs/findings.md`, five lines each; decisions go here, six lines
  each; everything else is a commit message and a `CHANGELOG` line. Working notes during a build are
  scratch files **outside** the repository.
- **Reason**: the evidence chain lives in `tests/`, not in prose about `tests/`. A guard still goes
  red when the defect is injected, and the demonstration can be re-run in thirty seconds; a document
  describing that demonstration is commentary, and commentary is what accumulated.

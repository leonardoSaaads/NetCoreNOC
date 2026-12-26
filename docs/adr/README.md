# The decision log

Every scope-ambiguity resolution and notable engineering choice, one file each, numbered, with the
reason. [`INDEX.md`](INDEX.md) lists them by release. `#N`, `ADR #N` and `DECISIONS #N`, anywhere in
this repository, name the file whose name starts with that number (#566).

## Format

`NNNN-its-title.md`: a heading `# N. Title`, a line `Release: vX.Y.Z`, then about six lines —
**Decision**: what was chosen; **Reason**: why, including the trade-off accepted. An entry may add a
**Measured** bullet where a number is what settled it, and that bullet is never dropped when an entry
is condensed. After adding one, run `make adr-index`.

## Rules

- **Numbered in sequence, never renumbered.** Gaps are deliberate.
- **A later decision that supersedes an earlier one references it by number rather than editing it.**
  A project whose entries can be edited has entries nobody can cite.
- **An entry may be removed only when no code and no live document cites it**, and condensed only
  down to its decision, its reason and its measurements (#201).
- **Security-relevant ambiguity resolves toward the stricter option**, and scope is never expanded to
  resolve ambiguity.

v0.15.0 removed the 50 entries nothing cited and condensed the 146 that survived it (#201). Their full
original text is at commit `3ecf237` — see [`../record.md`](../record.md) — and it is worth reading
when an entry below 200 reads as an assertion rather than an argument: the argument is there.

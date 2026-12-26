# 375. The release table is brought current, and maintenance windows move from v0.16.8 to v0.21.0

Release: v0.21.0

- **The table had gone stale in the exact way it exists to prevent.** `docs/plans/releases.md` calls
  itself *"the single source of truth for what each release is"*, and it ended at **v0.18.1** while
  the tree read `0.20.0`. Two shipped releases had no row, so the document answered *"what is
  v0.19.0?"* with silence and `CHANGELOG.md` answered it with a theme.
- **Worse, it answered a question wrongly.** The **v0.16.8** row claimed `maintenance-windows`.
  That is what #100 built this whole guard for — two documents answering the same question
  differently — and the guard could not see it, because a row with no `<!-- release-claim -->`
  marker anywhere else in the tree is consistent with everything.
- **What ships**: rows for v0.19.0 (`operators-day`) and v0.20.0 (`value-is-the-control`), both
  written from `CHANGELOG.md` rather than from memory, and v0.21.0 (`maintenance-windows`).
- **The v0.16.8 row is re-keyed, not deleted.** `planned-work-deferred` says where the content went.
  Deleting the row would leave a reader who finds `v0.16.8` in an old brief with a hole and no
  explanation, which is the failure #199 names about condensing a record.
- **Why the content moved at all**: the v0.16 block's own reasoning put maintenance windows after
  the severity census, and #364 is the rest of the answer — a severity *rule* needs a severity
  *placed*, which is D5, which had not been built. Shipping windows at v0.16.8 would have shipped a
  filter that admitted nothing on any real estate.

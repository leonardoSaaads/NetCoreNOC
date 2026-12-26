# 253. An unattributable historical `closed` becomes `resolved` / `unattributed`

Release: v0.16.0

- **Decision**: `0014` maps `status='open'` → `open`; `status='merged'` → `resolved` with
  `resolution='merged'`; `status='closed'` → `resolved` with **`resolution='unattributed'`**, a
  value that means *"this situation left before v0.16.0 and nothing recorded why"*.
- **Reason**: today `closed` conflates operator-closed and idle-swept, and no column distinguishes
  them. Writing `idle` would be a **guess about content** where `0008`'s one permitted data write is
  explicitly a **marker about provenance** — the same distinction that made `legacy_capture` a
  marker rather than a verdict on a label's quality. `merged` is different in kind: it is knowable
  exactly, because `merge_situations` itself wrote it.
- **Trade-off**: a sixth `resolution` value that every reader must handle, forever, for rows nobody
  will write again. Accepted, because an operator auditing two months later must be able to tell
  *"nobody looked at it"* from *"we do not know"*, and a value that says "unknown" is the only
  honest way to say so.
- **Correction to the brief**: Part IV.3 asks for *"a fifth value meaning 'before this release,
  unknown'"* while Part V.1 already registers five (`operator | self_cleared | idle | merged |
  manual_clear`). It is the **sixth**. The count is the brief's; the decision is unaffected.
- **Measured** (Phase 1, on a populated v0.15.5 database driven through the eval corpus): the
  counts of each `status` before the migration and of each `(status, resolution)` after it are
  recorded by `test_upgrade.py::test_v0155_upgrade_applies_0014_and_attributes_nothing_it_cannot`,
  which asserts the two agree row for row and that no row gained a `resolution` the old schema
  could have justified.

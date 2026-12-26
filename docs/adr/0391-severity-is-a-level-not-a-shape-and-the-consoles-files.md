# 391. Severity is a level, not a shape; and the console's files are revalidated

Release: v0.23.0

- **Supersedes the glyph half of #386.** Circle for critical, triangle for major, and so on asked
  the operator to learn an arbitrary code. A severity is an *ordered* quantity, so it is drawn as
  one: four bars filled to its level — critical 4, major 3, minor 2, warning 1, indeterminate 0,
  unplaced dashed — beside its colour and its word. Ordered, legible without colour, and read the
  same way as a signal meter. One component (`SeverityLevel`) draws it everywhere.
- **Why the old glyphs survived a release that had removed them**: the UI's files carried no
  `Cache-Control`, so a browser kept the previous `app.js` heuristically. Every console file is now
  served `no-cache` with a content `ETag` (sha256), and answers `304` to `If-None-Match`: the
  browser asks every time, downloads only what changed, and an upgrade is seen on the next load.

# 383. The graph is hand-written and deterministic, and d3 leaves the tree

Release: v0.22.0

- **Items 6, 10, 11, 12.** The force layout never settled the same way twice, labels could not be
  read without zooming, clicking a host did nothing, the canvas was not reachable by keyboard or by
  the test harness, and the screen needed paragraphs to explain it.
- **Item 10's accessibility statement did not vanish; it stopped being true.** It said the drawing
  was not keyboard-operable and had no screen-reader equivalent. Both are fixed, and what remains
  worth saying is the drawing's accessible name (*"Network graph: 23 elements, 3 learned
  relationships. Each element is a button."*).
- **`layout.js` places nodes from the topology alone** — connected components by a bounded
  Fruchterman-Reingold run from a seeded start, unlinked elements in a grid band — so the same
  estate draws the same picture whatever order the API returns it in. Labels are chosen per width
  (`s`, `m`, `l`) so that labels do not collide on a phone.
- **Nodes are `<button>`s** with an accessible name ("127.0.0.4: 501 active alarms, 2 learned
  relationships"). Selecting one writes `?ne=` and opens the element panel (its situations and
  recent traps); the selection is a permalink.
- **One table, "Elements by load"** replaces the two that said the same thing (item 12).
- **d3 (279 706 bytes), `vendor.js` and the lazy loader are deleted**, with their NOTICE entry,
  licence and checksum. The shipped UI loads one script, `/app.js`, and a guard says so. No charting
  or map library replaces it.

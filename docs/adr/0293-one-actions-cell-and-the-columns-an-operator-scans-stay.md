# 293. One actions cell, and the columns an operator scans stay columns

Release: v0.16.4

- **Decision** (decision 6): the member row's three declaration controls and the hand-clear collapse
  into **one trailing actions cell**; the mark checkbox keeps its own leading column and reaches the
  tap floor; the frozen-updates count becomes a symbol. An editor's row goes from **eleven** columns
  to **six** — the six a viewer already has, plus mark and actions.
- **Correcting the brief.** §I.3 and `releases.md` both say *"nine columns for an editor"*. Measured
  in a browser at all three widths it is **eleven**: `mark, device, nameNe, class, nameClass,
  instance, severity, declareSev, count, state, clear`. Nine was true before v0.16.3 added the third
  declaration column, and the note was written from the earlier count.
- **Measured, the reason it matters**: at 390 px the editor's table is **942 px** wide in a **340 px**
  box — **602 px** of horizontal scroll. At 820 px it is still **172 px** over. A viewer's six-column
  table overflows by 270 px at 390 and fits at 820, so the whole of the difference is the five
  editor-only columns.
- **What was rejected, and why**: *dropping columns by priority* — refused by #237 and still refused:
  an operator cannot tell a dropped column from an empty one, and these carry evidence. *A card
  layout below a breakpoint* — refused: the vertical scan down aligned numerals is why these tables
  are dense, and `.cards-below-720` exists for tables whose rows are facts, which this one's are not.
  *A second table for the editor's controls* — refused: it separates the control from the row it is
  about, which is the whole reason v0.16.3 put it there.
- **Trade-off accepted**: three declarations behind one cell is one more click than three cells were,
  on rows an operator declares on rarely and scans constantly. Every one stays reachable at every
  width above the tap floor, which is directive 2 and does not bend.
- **What the change measured, after**: eleven columns to **eight**; the editor's table from 942 px
  to **717 px**, so the overflow at 390 px falls from 602 to 377 and at **820 px reaches zero** —
  the member table fits a tablet for the first time. Controls below the 28 px floor: **72 to 0**.
- **F109, found by the same measurement and fixed here**: #237's frozen first column keeps the
  row's identity *"beside whatever the operator scrolled to"*, and the first column is the mark
  checkbox for an editor. Scrolled fully right at 390 px, a viewer's frozen cell read
  `127.0.0.0/24` and an editor's read **nothing at all**. The member table now freezes the mark and
  the device, with the mark column at a declared 44 px so the second offset is a number this
  stylesheet knows rather than one it hopes for.

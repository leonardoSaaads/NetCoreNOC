# 237. Three widths, and dense tables scroll with the first column frozen

Release: v0.15.3

- **Decision**: breakpoints at **1100 px** (below it the sidebar is a horizontal strip) and
  **720 px** (below it single-column, cards for the widest tables). Dense tables get horizontal
  scroll inside their own container with the first column sticky. Column-dropping and a card layout
  for *every* table were both rejected.
- **Reason**: a table that drops columns silently is worse than one that scrolls, because the
  operator cannot tell a missing column from an empty one; and a card layout applied to all of them
  destroys the vertical scan that is the whole reason these tables are dense. The frozen first
  column keeps the row's identity — device, or id — beside whatever the operator scrolled to.
- **Measured**: at 820 px the shipped console rendered **byte-identically to 1440 px** on every
  view of every role, because `max-width: 760px` was the only width the stylesheet reasoned about.
  Thirty-seven elements were outside the viewport at 390 px across three views (F80).

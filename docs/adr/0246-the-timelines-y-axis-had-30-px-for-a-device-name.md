# 246. The timeline's y axis had 30 px for a device name

Release: v0.15.3 · F83

- **Decision**: `PAD_LEFT = 82` as its own constant, and the tick text clipped to what it holds;
  the full name stays in the table below, which the caption already points at.
- **Reason**: `PAD = 30` was used for all four sides, and `d3.axisLeft` draws its labels to the
  *left* of the axis. A pad alone would not have been enough either — a device label is operator
  text of any length — so the pad fits an address and the label is clipped to it.
- **Measured**: `127.0.0.2` rendered at **x = −9** at every width, six elements outside the
  viewport at 390x844 with `document.scrollWidth == clientWidth`, so nothing scrolled and the axis
  was unreadable. Zero after. **The second defect this release found on a d3 screen that no
  assertion executes**, after v0.15.2's three — the pattern is now four for four, and both times a
  browser is what saw it.

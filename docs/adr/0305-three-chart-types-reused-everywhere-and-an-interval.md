# 305. Three chart types, reused everywhere, and an interval is not one of them

Release: v0.16.6

- **Decision** (decision 2): three, and every chart in the console is one of them. **`Series`** — a
  time axis carrying `line` or `column` marks. **`Bars`** — horizontal categorical magnitudes, the
  value printed as text beside each bar. **`Map`** — a deterministic grid, one cell per element.
- **The ceiling is the decision.** Two marks inside `Series` rather than two types, because "line or
  columns over time" is one question asked two ways and the timeline's own chart-type control
  (decision 8) is exactly that choice.
- **The fourth candidate was refused**: a dot-and-interval chart for the four named quantities. An
  interval of `0.0123 [0.0011, 0.0456]` has to be *read*, not eyeballed, at 390 px; and four of them
  drawn on one pair of axes is a picture that invites the composition
  `PREREGISTRATION-0.10.0.md` §5 forbids. They keep the table `views/parts/verdict.js` already
  gives them, and what this release adds beside it is each quantity's value **over decisions**,
  which is a `Series` and is four separate small charts rather than one.
- **Trade-off accepted**: an estate of thousands of elements will outgrow one `Map` cell per
  element. The cap is stated on screen and the remainder counted, rather than the grid becoming
  unreadable in silence.
- **Measured**: the three cover **11 of the 11** charts this release draws; none needed a fourth.

# 309. Urgency is animated in CSS, and motion is never the only encoding

Release: v0.16.6

- **Decision** (decision 6): a heavily-alarming mark gets a CSS `@keyframes` pulse **and** a static
  second encoding — a ring whose stroke width follows the load — **and** the exact count in its
  `<title>` and in the table beside it. Any one of the three carries the fact alone.
- **Why the animation lives in the stylesheet**: `style.css` already ends with
  `@media (prefers-reduced-motion: reduce) { * { animation: none !important } }`, so a CSS animation
  honours the preference **by construction** and a guard can assert it by reading one file. A
  JS-driven animation would have had to re-implement that rule and could not be checked against it.
- **Reason for the static encoding**: an urgency carried only by motion fails for the same operator
  colour-alone fails for, and #277's three-encoding rule for severity is the same rule.
- **Measured** in Chromium: with `prefers-reduced-motion: reduce`, `animationName` is `none` on
  every urgent mark; without it, the pulse runs. The ring is 3 px against 1 px at both settings, so
  the mark is distinguishable with motion off.

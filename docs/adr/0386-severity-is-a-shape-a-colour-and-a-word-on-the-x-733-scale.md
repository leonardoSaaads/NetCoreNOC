# 386. Severity is a shape, a colour and a word, on the X.733 scale

Release: v0.22.0

- **Items 3 and 4.** The glyphs `▲ ◆ ● ▬ ? ∅` were geometry, not severity, and rank 3 read `low` where the
  vocabulary says `warning`.
- **One chip (`widgets.SeverityChip`)**: an octagon, a triangle, a diamond and a square for the four
  placed bands; an empty ring for `indeterminate` (the element's own "I do not know"); a broken
  ring for `unplaced` (the appliance never read one). Every chart line carries the same shape and
  a distinct dash, so the Overview's per-band chart survives greyscale.
- **`unplaced` is its own band everywhere** — census, chart, element panel — never folded into a
  placed band and never dropped from a total.

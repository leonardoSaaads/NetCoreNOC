# 277. Filled pills, ordered by luminosity, and the glyphs stop repeating

Release: v0.16.2

- **Decision** (decision 5): `SeverityCell` renders a filled, rounded badge. Five bands, each with
  its own fill, its own ink, its own **distinct** glyph and its text — the rule `format.js` has
  documented since v0.13.0, now true of the glyph as well.
- **Reason the glyphs changed**: `critical` and `major` both rendered `▲`. Two adjacent bands that
  share a glyph AND sit two hue-steps apart on the red-orange axis are one encoding, not three, and
  they are the exact pair that collides under deuteranopia. They are now `▲` and `◆`, with `●` for
  minor, `▬` for low and `?` for unknown — five shapes no two of which are confusable at 11 px.
- **The luminosity ladder, which is the accessibility rule made mechanical**: the fills descend in
  weight from a deep saturated red at CRITICAL to a light neutral at UNKNOWN, so the ordering
  survives when hue does not. Colour, glyph and text are three encodings and any one of them alone
  carries the rank.
- **Why the fill is a token pair and not a filter over the existing colour**: the existing `--alarm`,
  `--major`, `--minor`, `--low` and `--unknown` are **text** colours chosen to be legible ON the
  background. Reusing one as a fill would put ink on a colour that was never picked to hold it, and
  the two themes would fail in opposite directions.
- **Trade-off accepted**: ten new custom properties per theme block, which is the one exception Part
  VII rule 3 allows. No icon set, no design tokens beyond the severity colours.

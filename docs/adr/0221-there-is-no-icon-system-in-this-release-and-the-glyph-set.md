# 221. There is no icon system in this release, and the glyph set is stated rather than replaced

Release: v0.15.2

- **Decision**: the 17 Unicode glyphs in `registry.js` stay, and no inline-SVG module is added.
- **Reason**: choosing marks that read as one family is choosing what the product looks like, which
  #223 gives to v0.15.3. Replacing 17 glyphs with 17 hand-drawn paths inside a repair release would
  spend the release's whole visual budget on the half of the problem that is not broken: a glyph
  renders, is announced correctly (each is `aria-hidden` beside a text label), and is legible.
  Inline SVG in one module remains the right answer; it is the *when* that moves.
- **Measured**: 2 `<svg>` elements in the console, both data surfaces. The glyphs are decorative in
  every one of their 17 call sites — `nav-glyph` is `aria-hidden="true"` and carries a `nav-label`
  beside it — so none of them is load-bearing for a screen reader today.

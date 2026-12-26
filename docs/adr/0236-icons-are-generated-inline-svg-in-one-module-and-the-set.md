# 236. Icons are generated inline SVG in one module, and the set is exactly what renders

Release: v0.15.3

- **Decision**: `ui/app/icons.js` exports one `Icon` component over a table of path data — 24x24
  viewBox, 1.5 px stroke, `currentColor`, `stroke-linecap="round"`, no fill. Seventeen view icons,
  the actions the console actually has, and nothing else. `aria-hidden` beside a text label at
  every call site, exactly as the glyphs were.
- **Reason**: `tests/test_build_step.py` rules out an icon package and `test_supply_chain.py` would
  demand a checksum and a licence for a vendored set — which is the argument for *drawing* them
  rather than acquiring them. The seventeen Unicode glyphs came from four blocks and rendered at
  whatever weight the operator's font stack chose; they were never a family (#221).
- **Measured**: `registry.js` had **zero `icon:` entries** and seventeen `glyph:` ones. A test walks
  the module and the call sites and fails on an icon nobody renders, so the set cannot grow past
  what is used (VII.3).

# 302. The tick and the target are separate sizes

Release: v0.16.5

- **Decision**: the `input` keeps `--tap` (28 px) on both edges and is the hit area; `::before`
  draws the box at `--glyph`, which is **18 px where there is a mouse** and the full 28 px where
  there is not.
- **Reason**: F103's repair set `width`/`height` to `--tap`, which fixed the target and overshot
  the glyph — 28 px of drawn checkbox in a 39 px row. Shrinking the input would reopen F103.
- **The attempt that failed, kept because it looks right**: `box-sizing: content-box` with
  `width: 18px; padding: 5px` should give an 18 px glyph in a 28 px border box. Chromium measured
  **`padding: 0px`, hit area 18×28** — a native control at `appearance: auto` is laid out by the
  engine's widget code and **discards padding**. Hence `appearance: none` and a drawn box.
- **Not a `data:` URI for the tick**: `img-src 'self'` in this appliance's CSP does not permit one,
  and a silently blocked background is a checkbox with no tick. Two rotated borders instead.
- **Measured**: hit area **28×28 at every width and both pointer types**, corner clicks toggle,
  drawn glyph 18 px on a mouse; row height 43 px → 39 px.

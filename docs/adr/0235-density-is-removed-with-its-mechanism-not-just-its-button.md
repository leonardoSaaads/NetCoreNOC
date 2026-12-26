# 235. Density is removed with its mechanism, not just its button

Release: v0.15.3

- **Decision**: delete the control (`shell.js`), the cookie and both accessors (`theme.js`), the
  `:root[data-density="comfortable"]` block (`style.css`), the harness's three reports of it, and
  the assertion that called it *"a first-class choice"*. One type scale, one spacing scale.
- **Reason**: removal beat completion. `comfortable` moved four tokens and **one step of the type
  ramp** (`--fs-md` 13→14), so the ratio to `--fs-lg` closed from 1.23 to 1.14 in one density and
  nothing else moved with it — two different sets of relationships, one of them chosen by nobody.
  DECISIONS #45 is why the mechanism goes too: a knob removed while its mechanism stays is worse
  than either.
- **Measured**: every reference, found by grep rather than memory — `style.css` (2), `theme.js`
  (6), `shell.js` (5), `tests/domharness/run.mjs` (3), `tests/test_security_ui.py` (1),
  `docs/console.md` (1). Nothing else in the tree reads `density()` or `data-density`.

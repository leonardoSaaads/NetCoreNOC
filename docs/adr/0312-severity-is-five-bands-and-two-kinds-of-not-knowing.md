# 312. Severity is five bands and two kinds of not-knowing, and the unplaced band is the headline

Release: v0.16.7

- **Decision** (decision 1): the Overview's first band counts **active** alarms into the bands
  `app/format.js` already renders — `critical`, `major`, `minor`, `low` — plus **`indeterminate`**
  (the vocabulary's own rank 4, a placement on no scale) and **`unplaced`** (nothing known). Six
  cells, never five, and `unplaced` is a cell of the same kind as the others rather than a footnote.
- **The unplaced band is never summed into a total that implies placement.** The panel prints
  *"N active alarms, M placed"* and the two numbers are different numbers. A band the appliance
  cannot reach renders its count, never `0`; a band it can reach and finds empty renders `0`.
- **Reason**: `engine/correlate/severity.py` refuses to name a severity two independent tests have
  not confirmed, and that refusal is the product working. A panel that folds the refusals into a
  total, or draws four zeros beside them, spends the honesty the engine paid for. **The failure
  mode is not a missing feature; it is a confident one.**
- **A seventh state is named rather than placed**: a learned `int`-kind rank outside the bundled
  vocabulary (F99) is a vendor's own numbering, and placing it needs *that NE's* whole rank set,
  which an aggregate does not have. Those alarms count as **`vendor_scaled`** and the panel says so.
  Placing them here would let the panel and the alarm's own pill disagree about the same alarm.
- **Trade-off accepted**: six cells is more than four, and on a corpus where five are empty the
  panel is mostly zeros and one large number. That is the true picture of a zero-config appliance on
  its first day, and it is the picture the maintainer has never been shown.
- **Measured**, ten scenarios replayed separately through real UDP into ten fresh databases:
  **2 119 alarms, 2 119 with `severity IS NULL`** — `background_noise` 24, `camera_nvr` 300,
  `chassis_card_fail` 99, `decoy_varbinds` 240, `dual_incident` 8, `fiber_cut` 8, `flapping_noise`
  1, `olt_storm` 501, `pon_dying_gasp` 926, `pon_pon_port_down` 12. **No scenario produces one
  confirmed severity.** The three-scenario estate this release is driven against holds **1 716
  alarms, 1 716 unplaced**.

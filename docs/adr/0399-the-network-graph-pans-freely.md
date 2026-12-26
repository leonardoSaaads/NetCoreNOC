# 399. The network graph pans freely

Release: v0.24.0

- The view centre may be anywhere inside the drawing at every zoom, 1× included; it was clamped so
  that at 1× the map could not move at all.
- **The drag itself lost movement**: each pointer move read the view from component state, which
  Preact applies at the next render, so several moves between two frames each started from the same
  stale view. The component now keeps the view the next gesture starts from synchronously. Measured
  in Chromium: a 10 % drag moves the map 10 %.

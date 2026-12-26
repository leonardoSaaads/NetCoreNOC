# 303. The health control opens on hover; the bell does not

Release: v0.16.5

- **Decision**: hover opens the health panel behind `(hover: hover) and (pointer: fine)`, with a
  120 ms open delay and a 260 ms close delay. The bell opens on click only. Both still open on
  click at every width, and a click **pins** the panel against the pointer wandering off.
- **Reason**: health is a glance — the operator wants to confirm the appliance is fine and carry
  on, and a click for that is a tax on the common case. A warning is something they will act on,
  and opening that panel by crossing it while reading the work area is an interruption nobody asked
  for.
- **Why the media query is not optional**: a touch browser synthesises a hover from the tap that is
  also the click, so without it the panel opens on hover and the click closes it again — a control
  that visibly does nothing.
- **Why both delays**: 120 ms so a pointer crossing the bar does not fling panels open; 260 ms
  because reaching the panel means leaving the 28 px opener, and a panel that vanishes on the way
  cannot be read.
- **Measured**: opens on hover, survives the pointer entering the panel, closes on leave, the bell
  ignores hover, a pinned panel survives leaving, Escape closes it, and hover works again after —
  eleven assertions in a driven browser.

# 220. Below 760 px the repair is the link row, not the panel

Release: v0.15.2

- **Decision**: the narrow-viewport rule that hid `.context` goes with the panel (#219), and the
  per-term contributions are made readable at 390 px by letting `.linkrow` wrap. No drawer, no
  second route, no inline expansion.
- **Reason**: the constraint is that the per-term contributions must be reachable on any device the
  operator has. They already were — they render in `#work`, not in the panel — so the drawer the
  brief anticipated would have solved a problem this console does not have. What is actually broken
  is narrower and cheaper: the row they sit in overflows and clips.
- **Measured**: at 390x844 the *"Why these were grouped"* section exists, is visible, is inside
  `#work`, and shows all 90 term numbers. Every one of the 30 `.linkrow` boxes overflows by 51 px
  and all 30 `.linkpair` labels fall outside the viewport with no scrollable ancestor (F67). At
  1440x900 the same measurement is 0 px and 0 labels.

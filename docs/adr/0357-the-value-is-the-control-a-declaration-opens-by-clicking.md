# 357. The value is the control: a declaration opens by clicking the thing it declares

Release: v0.20.0

- **The complaint**: *"instead of clicking on a specific action button, it would be more intuitive
  to simply click on the device to change its name. It would be easier to click on the severity
  level to change it, rather than clicking 'Edit severity' and then changing it."*
- **What was there**: three buttons — `Declare element`, `Declare class`, `Declare severity` — in
  one actions cell at the end of every member row, to edit three values that were already on the
  same row, one to four columns away. On a table that reaches 1 051 rows that is 3 153 buttons,
  none of them beside the thing it changes.
- **What ships**: `Declaration` takes a `face`, which is what goes **inside** its opener. The
  class, the title and the click stay in `declare.js`, so a control that opens this editor is the
  same control to every reader — the DOM harness still finds all three by `.declare-open`, and
  the worded opener is still the default for a caller with no value to click.
- **The affordance is at rest, not on hover.** Measured in Chromium at 1280 px: with the underline
  only on `:hover`, a column of device names is indistinguishable from the plain text it replaced,
  and an operator who never happens to hover never learns the value is editable. A faint dotted
  underline says so; hover makes it solid and takes the accent.
- **The actions cell keeps the hand-clear alone.** A hand-clear has no value to click: it asserts
  that an alarm which never cleared should be treated as cleared, which is not a property of
  anything on the row.

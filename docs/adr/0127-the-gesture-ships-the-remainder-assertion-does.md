# 127. The gesture ships; the remainder assertion does not

Release: v0.9.1

- **Decision**: ship the exclusion checkboxes; leave the remainder assertion to the API and the
  schema. (v0.9.1)
- **Reason**: the card already renders the member table, so the exclusion is a selection on rows
  already on screen — no panel, no modal, no new file. The remainder assertion is not a property of
  a row, so it needs a control of its own, and that is a **second gesture**, which must not be
  manufactured to save a click.

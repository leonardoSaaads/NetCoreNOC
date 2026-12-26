# 387. Dismissing a warning is a per-user snooze, and security posture is never silently invisible

Release: v0.22.0

- **Item 1, pushed back.** The request was "let me dismiss notifications". The warnings are
  re-evaluated on every poll from the appliance's state, so a delete would come back in 30 s — and
  a dismissible *"traffic is accepted from anywhere"* is the warning most worth not dismissing.
- **`notice_snooze` (migration 0024)**: per user, keyed on the warning's text digest, 24 h, 7 d, or
  "until it changes" (the text is the key, so a changed warning returns). Audited.
- **A security-posture warning's snooze always expires** (24 h or 7 d; "until it changes" is a
  422). `crosscutting/posture.py` defines those texts once, and the runner emits them from there.
  **An admin always sees who has snoozed one.** The bell keeps a muted count of snoozed warnings.
- **Only a warning currently shown can be snoozed**: a digest of text nobody is shown is a 404, so
  the route is not an oracle for what the appliance might warn about.

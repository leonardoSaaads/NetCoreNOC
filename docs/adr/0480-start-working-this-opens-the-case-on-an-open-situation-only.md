# 480. Start working this opens the case, on an open situation only; the password meter and the cards after Paperclip

Release: v0.31.0

- **Context**: every gesture on a new situation — confirming its grouping, correcting it, merging,
  a hand clear — opened it, and an open situation got its NOC case in the same transaction (0034's
  trigger). The owner's reading of a storm: ten situations arrive, one is the root cause the others
  propagate from, and the NOC should work that one; the button *Start working this* sat on a new
  situation, before anyone had said the grouping was right.
- **Decision** (`migrations/0043_case_on_request.sql`, `store/noc_cases.py::noc_case_open`,
  `api/routes/cases.py`): two decisions, two gestures. **Is the grouping right?** — confirm or
  correct it, and the situation is `open`, the Broker's business as before. **Does the NOC work
  it?** — *Start working this*, offered only on an `open` situation with no case
  (`POST /api/noc/cases/{sid}/open`, `cases.work`, scoped), creates the case with the priority
  mapping the trigger used. A new situation answers 409 ("confirm or correct the grouping
  first"), a resolved one 409, a second press returns the case. The trigger is dropped; cases that
  exist are untouched. The situation's card reads its case (`GET /api/situations/{sid}` → `case`)
  and links to it once it exists. Audited as `noc.case.open`.
- **Decision** (`ui/app/password.js`, `ui/style.css`): the length meter on the first sign-in, the
  account page and recovery is **four segments** across the field (three fill on the way to the
  minimum, the fourth at it), a short sentence and a count (`10 / 12`, `23 characters`,
  `130 / 128`); the reveal control sits inside the field's box, which carries the border and the
  focus ring.
- **Decision** (`ui/app/widgets.js::SectionMark`, `ui/style.css`): every card and section of the
  Broker's and the NOC's overviews and of Settings leads with its mark, as Paperclip's cards do;
  the Settings tabs carry theirs; the network graph sits on a quiet dot grid with ring nodes on a
  tint of their state and softer links; chart legends are pills with round swatches; the Models
  tab's choice lost the fieldset's stray border.
- **Reason**: the NOC's queue should hold the cases somebody decided to work, not every
  grouping somebody confirmed; and the console's identity (ADR #479) applied to what it had not
  reached yet.

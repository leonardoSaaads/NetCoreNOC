# 428. Pending: a model never grows a situation an operator confirmed

Release: v0.27.0

- **Context**: the maintainer saw traps added to situations already `open`. #382 made `open` mean
  *an operator accepts this grouping as something to work*, but the correlator kept growing it like
  a `new` one — confirmed work changed under the operator, on the model's opinion alone.
- **Decision**: a fourth state, `pending`, and one rule enforced in one place
  (`engine/operate/proposals.py`): **an `open` situation's membership changes only by an operator's
  act.** When the model would place an alarm — or fold a `new` situation — into an `open` one, it
  goes into a `pending` situation that **proposes** to join it (`proposed_into`, and the model's
  probability, `proposal_confidence`). Further alarms reuse the proposal. Two `open` situations are
  never merged by a model, and a pending bag only folds into one proposing the same target.
- **The answers**, `POST /api/situations/{sid}/proposal`, the merge's capability and scope:
  - **accept** — the operator's merge exactly: the bag joins its target, which stays `open`, and the
    cross pairs become **positive labels** through the path every merge already feeds;
  - **reject** — the bag becomes `new`, a situation of its own; its cross pairs become **negative
    labels** (`proposal_negative_pairs`), and the engine never proposes that bag to that target
    again (reloaded at start from `proposal_decision`).
  - Both write `proposal_decision` with the two bags as they stood, so each model's acceptance rate
    — the fast loop's report card — is a query, shown on the Judge screen.
- **Lapse**: a proposal whose target leaves `open` returns to `new` at the next maintenance pass.
  An operator who works a pending bag on its own terms (promote, split, move…) makes it `open`.
- **Schema**: migration `0027`, additive; `status` gains a value (no CHECK, as since `0001`);
  `LIVE` includes `pending`. On a schema without `0027` the guard proposes nothing and the engine
  behaves exactly as in v0.26.0 (`tests/test_upgrade.py`).

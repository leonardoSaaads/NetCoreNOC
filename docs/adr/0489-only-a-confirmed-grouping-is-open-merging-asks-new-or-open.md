# 489. Only a confirmed grouping is open; merging asks New or Open and offers the likely ones

Release: v0.31.0

- **Context**: the maintainer measured *Grouping is wrong* as almost never pressed: an operator who
  finds a grouping wrong fixes it — merges it with the situation it belongs to, or moves the members
  that do not belong. Every one of those gestures (move, merge, split, a hand-clear) also promoted the
  situation `new -> open`, so a merge of two new situations opened the survivor before anybody had
  accepted what the merge built. And a situation merged away stayed in the list as
  "(no members) · 0 alarms".
- **Decision** (`store/situations.py` TRANSITIONS, `api/routes/lifecycle.py`, `annotate.py`,
  `operate.py`): **only *Confirm grouping* opens a situation** — a `confirm` verdict, the model's own
  confirmation under autonomy, or the bare promote a program asks for. `move`, `merge`, `split` and
  `hand_clear` have no state edge; a situation an operator splits off is created `new`; a `split`
  verdict (API) is still recorded as evidence and opens nothing.
- **Decision** (`ui/app/views/parts/decide.js`, `restructure.js`): *Grouping is wrong* is gone from
  the card. In its place, in the same bar: **Merge another situation in**, and **Move N members
  elsewhere** once members are ticked. Either asks first **New or Open**, then lists the situations
  of that status **most likely related** — `GET /api/situations/{sid}/related`, ranked by devices in
  common, the same customer (never the default organization) and how close they started, each row
  saying why — with **Back** to the choice. The picked one joins this situation, except that a New
  situation merged with an Open one goes into the Open one: confirmed work, perhaps with a NOC case,
  never disappears into a grouping nobody has confirmed.
- **Decision** (`views/situations.js`): a situation with no member left is not listed; its own
  address still opens it.
- **Reason**: the state says whether a person accepted the grouping, and restructuring is how the
  grouping is corrected before that. Negative evidence is not lost: a move and a split assert their
  departing members apart from the rest, as the marked verdict did.

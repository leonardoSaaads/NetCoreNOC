# 358. Restructure asks for a selection, then a destination — and the typed id is gone

Release: v0.20.0

- **The complaint**, and it is the sharpest in the brief: *"The most serious issue for me is the
  'Restructure this situation' section. It completely violates UI/UX principles. Users should be
  able to select alarms (with the 'Move' option appearing only after selection)... clicking 'Move'
  could immediately display open situations where the alarms could be moved — the same applies to
  'Merge'."*
- **What was there**: a heading, a paragraph, a confidence slider, **two number fields asking an
  operator to type a situation id from memory**, and three buttons, two of which were disabled
  with a tooltip explaining what to do first. The stylesheet had **no rule for any of it**.
- **The old defence, and why it no longer holds.** This module's header argued that *"the id is
  the identity — it is what an operator pastes into a chat during an incident"* and that *"a
  dropdown of every open situation is a search problem, which is v0.16.1's"*. The id is still the
  identity and the picker still shows it; what changed is that recalling it is no longer the
  operator's job. v0.16.1 shipped, and the filter in the picker is that search.
- **Split is not removed; it is where it belongs.** `operator_split` is *"move these to a situation
  that does not exist yet"*, so it is the first row of the same destination list rather than a
  third control asking a different question. The route and the evidence it writes are unchanged.
- **A multi-member move is several `/move` calls**, in order, reporting the first refusal. The
  route moves one alarm because what it asserts is about one alarm's membership, and the console
  does not invent a batch route to make its own layout tidier.

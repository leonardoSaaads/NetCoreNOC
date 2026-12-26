# 564. A screen asks only what it cannot guess

Release: v0.31.0

- **Context**: every screen was driven in a real browser, following a trap — brokers by port, range
  and proxy, situations, a case, its customer, routines, agents, people — at 1280 and 390 px, light
  and dark. The numbers were right and the screens said too much: forms of fifteen fields for one
  answer, a sentence under each tile, empty tables with headings over nothing, a review step
  repeating what had just been typed, a removal pressed twice before it asked for its proof.
- **Decision**:
  - **A default is shown, not asked.** What a form can guess is a closed part (`widgets/fold.js`):
    its mark, its name, and the value it holds. A field refused inside one opens it. Hiring an agent
    asks for its name; the connected AI provider, its model and its place are already chosen. A
    broker is added on one screen (amends #494's three steps).
  - **An empty screen is one sentence and the button for what comes next**, with the mark of its
    kind. A customer added opens its page; a provider connected offers to hire; a situations list
    with nothing new links to the pending and the open.
  - **A number is where it is used.** The situations' counts are on their tabs, not on tiles above
    them. The ranking of assets shows every severity when nothing is that severe and nobody chose
    one: it said *none* over eight active alarms. The catalogue opens on the vendors seen.
  - **Work before the explanation of it.** Learning puts the judgements waiting first and the
    diagram of how they teach the models under them (amends #484's order).
  - **A removal asks for its proof on the first press**, the consequence still first.
  - A run that succeeded says how many of its tool calls were refused.
- **Bugs found on the way**: a second scroll bar over blank space on every long screen (a visually
  hidden label placed against the document); a customer's handle breaking a word at each accent
  (`s-o-joa-o`); copy buttons with the same name for a screen reader; `#/people` with no id saying
  *No such person* (it opens your own account).
- **Rejected**: a guided tour (a layer of text over a screen that still needs explaining); a
  component library (the console has no build step, and these are five rules, not widgets).
- Tests: `tests/ui/test_screens_dom.py`, `tests/ui/test_stylesheet.py`.

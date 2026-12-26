# 271. Entities and alarm classes both survive, and one of them was missing its verb

Release: v0.16.1

- **Decision**: neither screen is deleted or merged (decision 4). `views/classes.js` gains the
  control its own caption has promised since v0.13.0; `views/entities.js` is unchanged.
- **Reason — entities**: the brief's §12 calls it a duplicate of the graph. It is the graph's
  **only** keyboard-operable form — the drawing says so itself — and it carries the varbind
  profiler, which is the product's explainability claim one level below correlation and appears
  nowhere else. Deleting it would delete the only accessible path to the network view.
- **Reason — alarm classes**: *"a list with no statistics"* was the charge, and the answer is not
  statistics. The screen said *"a label you set here is cosmetic"* and **there was no control to
  set one**: `POST /api/labels {kind: "class"}` was reachable from no screen in this console. A
  screen that describes an action it does not offer is worse than one that offers nothing.
- **No statistics were added**, and that is Part VII rule 4 rather than an oversight: nothing
  serves a per-class alarm count, and the choice was between inventing a route for a number nobody
  named a question for and leaving it. Recorded as an open question rather than built.
- **No new capability**: naming a class is `label.write`, the same power that renames a device and
  names a situation (DECISIONS #260), and the screen gates its own control with `can()`.

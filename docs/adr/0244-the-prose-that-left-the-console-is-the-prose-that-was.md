# 244. The prose that left the console is the prose that was documentation

Release: v0.15.3

- **Decision**: delete the paragraphs that were explaining the project to itself, keep the ones an
  operator acts on. The largest single removal is the Overview's *"Reports that are not on any
  screen"* panel — a five-row table of shell commands on the first screen an operator opens.
- **Reason**: `docs/operate.md` lines 174–179 already list all five commands, and the Makefile
  documents each at length, so this was a third copy on a dashboard; it is **deleted rather than
  relocated**, which VII.6 asks for a reason for and that is the reason. What stayed is what the
  design doc defends: an empty state that says what will fill the screen, the graph's statement
  that it is not keyboard-operable, and *"a rate with no window is a number nobody can act on"*.
  A release that deleted all of it would be worse than the current state.
- **Measured**: **2 275 → 2 004 words** of rendered English, −12 %, by the method in the commit
  message rather than an unstated one. `overview.js` 310 → 216, `promotion.js` 201 → 157,
  `facts.js` 186 → 137. The v0.15.2 figure did not reproduce because its method was never stated;
  this one is a script, and the first version of it **under-counted** — it matched `hint="…"` but
  not the `hint=${"…" + "…"}` form this codebase also uses, so rewriting a concatenated hint as a
  plain one made the count rise while the prose fell. Both baseline and result above are measured
  with the corrected version, on both trees.

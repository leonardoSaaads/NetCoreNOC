# 90. `maintenance()` does not leave the engine, against both documents' module tables

Release: v0.7.3

- **Decision**: it stays, at 28 lines. (v0.7.3)
- **Reason**: a method touching the batch lock or the ingest path does not leave, and that outranks
  the module table. Both triggers fire on this one and nothing else: it takes the *same* lock object
  the batch commit takes, and calls a must-stay method. A reviewer asking *"what closes a situation,
  and under which lock?"* must not have to follow an import. Keeping it also removes the only call
  pointing from a mixin back into the engine, which is what lets the base stay a pure declaration
  site.

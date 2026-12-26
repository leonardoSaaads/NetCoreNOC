# 330. The lab's live state is a file, and it carries a sequence number

Release: v0.17.0

- **Decision** (decision 10): `testbed/state/phase` holds one word and `testbed/state/phase.seq` a
  counter. `python testbed/control.py cut` writes both atomically; the agents poll them.
- **Reason**: the maintainer's ask is a gesture made while watching the console, so the phase is
  state rather than a script argument. The agents are separate processes — separate containers under
  compose — and need to see a transition within a second of each other. A file on a shared volume does
  that with no port, no protocol and **no new runtime dependency** (directive 6), and it is the thing
  an operator can `cat` when the lab misbehaves.
- **Why the sequence number is not decoration**: without it an agent cannot distinguish *"still cut"*
  from *"cut again"*, and re-cutting is the fastest way to watch a situation form twice. A phase file
  alone makes the second cut invisible.
- **Trade-off accepted**: polling, at 0.25 s. A socket would be prompter and would add a protocol to
  debug; the lab's resolution is a human watching a browser, and 250 ms is under it.
- **Measured**: `cut` twice yields `(cut, 1)` then `(cut, 2)`; a corrupt `phase.seq` reads as `steady`
  rather than raising, so the lab's first second is not its most fragile.

# 600. A routine says which interfaces it is for

Release: v0.34.0

- **Context**: a routine matched on vendor and severity. On a Cisco optical network the span and the transponder are
  both *Cisco, critical*: the routine that reads a channel ran on the line amplifier, and could read nothing there.
- **Decision**: `match.interfaces` says how the interface's name starts: `Ots` for the span, `Optics` for the channel,
  `HundredGig`. A routine then works on the first alarm of the situation that fits, the root's first, so one
  situation with a cut span and three channels down has a routine for each kind.
- **Only the root's own customer.** A situation can hold alarms of elements that belong to different customers. A
  routine is taken to an element of the customer the case is of, and to no other.
- **Trade-off**: the beginning of a name and not a pattern. It is what an engineer types, and it cannot be written to
  take minutes to match.

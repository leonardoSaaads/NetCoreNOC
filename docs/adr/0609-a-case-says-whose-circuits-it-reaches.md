# 609. A case says whose circuits it reaches

Release: v0.34.0

- **Context**: "which customers are affected?" is the first thing asked in a cut, and was answered by memory.
- **Decision**: `engine/noc/impact.py` lists the circuits a case reaches. *Affected*: the circuit's path names a port in
  alarm or a device that does not answer, or the cables between two of its devices leave no way. *At risk*: a way is
  left, and it is a longer one. Each line says why. A protected circuit is not called down because one side of it is.
- **Nothing is guessed.** A circuit whose path names no element here cannot be judged: the screen counts it apart.
- **It informs and changes nothing**: neither which alarms go together, nor a case's priority. Zenoss and Oracle's UIM
  let impact weigh on both; here that waits until `make eval` shows it better, and it was not measured.
- **Each reader sees their own.** Somebody limited to some customers is given those, and is not told there are others.
- **Trade-off**: it is as good as the paths and the cables written down. It looks at 20 000 circuits, the case's own
  customers' first, and for a longer way from 500 devices; past those it tells only what has no way left.

# 502. The NOC's Overview is its set-up pictures until the first case

Release: v0.31.0

- **Context**: the Broker's Overview is three pictures of what to do until its first trap, and the
  overview itself from then on (ADR #483). The NOC's showed its three set-up panels (ADR #490)
  above an overview of empty tiles, and the panels left as soon as every step was done — so a NOC
  set up but without a case showed zeros, and one with a case but not set up showed both. The owner
  asked for the Broker's behaviour.
- **Decision**: until the first case reaches the NOC, the three panels are the whole screen, set
  up or not; set up, they say so ("Ready — waiting for the first case") and the third step is the
  one to do. From the first case, the overview alone. A reader who is not shown people and agents
  (below editor) sees "No case yet" instead of the panels.
- **Reason**: the same first case ends the panels for everyone (ADR #491), so the screen never
  shows a set-up checklist and live counts together.

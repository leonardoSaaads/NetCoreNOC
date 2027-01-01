# 617. An agent is stopped by who sees all it serves

Release: v0.35.0

- **Context**: pausing an agent was a kill switch, reachable from any scope. In the laboratory a person limited to one
  customer was offered *Pause* on the agent that worked the case of another, and the server would have done it. The
  agent's page also told them how many cases the other customers had open, and how urgent.
- **Decision**: a person limited to some customers (#499, #508) pauses or resumes an agent, or wakes it for its rounds,
  only when they see every customer it serves (#515). The server refuses anything else, and the page does not offer it.
- **On a case of theirs nothing changes**: they assign it to that agent, and wake it on it (#531).
- **Counts are of the cases a reader sees**: open cases in the list, and the runs and cases on the agent's page.
- **Trade-off**: an agent for everybody that misbehaves is stopped by somebody who sees everybody. A customer who
  needs a switch of their own has an agent of their own.

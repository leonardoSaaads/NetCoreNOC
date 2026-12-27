# 580. What a plugin is told waits in an outbox, in the database

Release: v0.33.0

- **Context**: a customer's email was sent once, and a chat or a pager had no way in at all. A notice lost to a
  timeout is a night nobody was called.
- **Decision**: what happens on a case is written by a trigger of the database (`noc_case_change`), in the
  transaction that did it. The leader turns it into one row for each plugin of that customer with a rule for it
  (`plugin_delivery`) and runs that rule, each plugin in its own worker and in order.
- **A trigger, not a call**: a case moves on a dozen paths (a person, an agent, the queue's clock, a merge). A
  path that forgot to tell the outbox would fail in silence.
- **At least once**: the answer is recorded after it arrives. A stop between the two repeats that request, which a
  receiver recognises by its key; recording first would lose it.
- **A plugin at fault waits; a notice at fault is given up on.** No answer, a limit or a revoked token hold
  that plugin alone, for 5 s to 5 min or what it asked. What stopped being true meanwhile is not told.
- **Measured** with every service answering 503 while a case was resolved: told 2 s after it opened; on their
  return each was told once, within 9 s, and nothing twice. With no plugin on, the cost is one look at an empty
  table for each change of a case.
- **Rejected**: a message broker (another thing to run and back up, for tens of notices an hour); a queue in
  memory (lost on a restart, and a standby would not have it).
- **Left out**: the customers' emails keep their own path, which records each attempt on the case's feed.

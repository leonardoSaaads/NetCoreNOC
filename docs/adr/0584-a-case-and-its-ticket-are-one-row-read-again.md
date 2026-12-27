# 584. A case and its ticket are one row, read again

Release: v0.33.0

- **Context**: a customer works in its own desk — Jira, ServiceNow, a system with TM Forum's TMF621 — and a plugin
  only wrote there. What its people answered, and whether they had closed it, stayed on their side.
- **Decision**: a document may say which saved value is the case's ticket (`ticket:`) and how it is read again. The
  link is `plugin_ticket`, one row for each plugin and case. Every 30 seconds the linked tickets of cases that are
  not closed are asked for by name, all in one request where the desk allows it, and what people wrote on one only
  when it changed.
- **Asked for by name, not "what changed since"**: no clock of ours meets one of theirs, an outage loses nothing, and
  a desk with a million tickets is asked about the ten that are ours. It needs no address of the appliance open to
  the internet, which a webhook would.
- **No echo and no memory of what was sent**: what a plugin writes begins as its document says (`notes.mine`) and is
  not read back, so a crash between sending and storing cannot bring it in. What it reads is posted under the
  note's own name there, which is also how a second reading knows it.
- **No second ticket**: opening goes through the outbox (#580) whoever asks, and where the desk can search, the
  ticket is looked for by the case's own key before it is opened. When a rule fails, those before it that only read
  are done again first, so a ticket whose answer was lost is found by the next attempt. An action that would open
  another where the case has one is refused.
- **A status is news, not an order**: a customer closing its ticket does not resolve the NOC's case. It is written on
  the case, and one that was waiting goes back to the queue (`customer_ticket`). The other way, a ticket opened here
  is finished with the case; one somebody linked is left to its people.
- **Whose it is is asked in every statement** that reads or writes a link (`WHOSE`, #580), the one that stores what
  came back included: a case that comes to touch a second customer's equipment while its ticket is being read takes
  nothing in.
- **Three official documents**: Jira Cloud (version 2 of its API where text is written, since version 3 wants its own
  document format), ServiceNow (Table API) and TMF621 v5. Each is the customer's to change.
- **Trade-off**: an answer arrives up to half a minute late. A desk with neither a search nor a field for our key may
  get two tickets when an answer is lost.
- **Left out**: attachments; the ticket's priority and assignee, which are each side's own; opening a case from a
  ticket, since a case here begins with an alarm.

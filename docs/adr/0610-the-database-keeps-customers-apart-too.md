# 610. The database keeps customers apart too

Release: v0.34.0

- **Context**: one customer must never read another's. The application filters each query, and has tests for it, but a
  query somebody forgets to filter would give everything.
- **Decision**: row-level security on the tables that hold a customer's book, its cases, its credentials, its plugins and
  its audit rows: 24 of them, and the five of ADRs #612 to #614. Each statement says for whom it runs
  (`netcorenoc.customers`): a list, everybody (`*`) for the appliance's own loops, and **nobody until it is said**. A
  request says nobody first and its reader's customers once it is authorized, so a route that forgets reads nothing.
- **A second wall, not a new one.** The application still filters, and answers the 404. AWS, Svix and ClickHouse
  describe it the same way: the mistake it catches is the forgotten `WHERE`.
- **What it does not hold**: the network itself (elements, alarms, situations, cables, syslog) is kept apart by the
  application alone, since most of it has no customer until somebody says whose it is. The schema's owner is not
  subject to it: an install that runs with one role has the application's wall only, and is told so at start.
- **What the server was told is never assumed.** After a rollback, a refused commit or a request cut short, the next
  statement says it again, and a pooled connection goes back saying it is the appliance's.
- **The setting is the session's**, so a transaction pooler would mix readers. The appliance already refuses one (ADR
  #575), and a backup that loses the setting is refused rather than written with rows missing.
- **Measured** on 40 000 circuits and 200 000 posts: every circuit 30 ms where it was 8; two customers' 6.9 where it was
  4.2; a case's impact 76 where it was 77; its posts 1.5 where it was 1.3.
- **Trade-off**: a policy is not a proof against somebody who can already run SQL as the appliance: that session can say
  `*`. It guards against our own mistakes.

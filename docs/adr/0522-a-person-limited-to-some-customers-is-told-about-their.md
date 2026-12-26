# 522. A person limited to some customers is told about their networks alone

Release: v0.31.0

- **Context**: a lab user limited to two of four brokers saw, on the Overview and its top bar,
  every broker's name and autonomy state, every customer's name and size, every account's username,
  the Default broker's models (the judge and the decider fell back to broker 1 for anyone), and the
  appliance's own health — the receiver's counters, the host, the trap backlog, its warnings: every
  customer's traffic at once. Each read was declared `unscoped` because it names no element.
- **Decision (per broker)**: `/api/decider`, `/api/judge`, `/api/search` and `/api/autonomy` name a
  broker and are `scoped`: one the caller cannot see is the 404 of one that does not exist
  (`broker_view.require_broker`, the one answer to "which brokers does this person see"). The
  glance at autonomy, its warnings and the kill switch cover the brokers the caller sees. The
  Overview shows the models of the Default broker when the person sees it, else of their first.
- **Decision (the appliance)**: its health — the receiver, the host series, the pipeline, ingest
  gaps, operator warnings and notices — is an unrestricted reader's; `/api/stats` and the stream
  carry `appliance: false` for anyone else and the console hides those panels. The customers list
  and the people a post may name (`people_view`) narrow to those the caller shares a customer
  with; a mention is offered only of people who can open the case.

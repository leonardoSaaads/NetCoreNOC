# 518. Mentions in a case's feed wake an agent and ring a person's bell

Release: v0.31.0

- **Context**: as in Salesforce's Chatter, the NOC and its customers name someone in a case's feed
  to have them look — a demanding customer names the agent; an agent names its manager.
- **Decision (writing)**: typing `@` in the composer lists who the post may mention
  (`GET /api/noc/cases/{sid}/mentionable`): the working agents that serve the case's customer, and
  every enabled person for a reader who may be shown people. The pick is written as `@[Name]`
  followed by its kind and id in parentheses (`agent:3`, `user:7`) and drawn as a chip. A viewer
  (who is not shown people, #402) is offered agents as "NOC agent" only and may not mention a
  person (403). An id that names
  nobody is refused before anything is written; at most ten per post.
- **Decision (agent)**: a mention wakes a working agent that serves the case's customer — a run of
  trigger `mention`, coalesced as every wake-up is — whose first message says to read the post and
  check its claims on the devices before repeating them. A paused agent, or one serving other
  customers, is not woken, and the post's answer says why.
- **Decision (person)**: a mention is a row under the bell (`noc_notification`, migration 0051)
  until read (`GET /api/me/mentions`, `POST /api/me/mentions/read`); never the author's own. The
  list shows only mentions on cases the reader's scope opens and posts they may read, so a mention
  never discloses a case.

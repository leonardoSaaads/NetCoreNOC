# 568. A case's owner follows its agent, and a name typed by hand is a mention

Release: v0.31.0

- **Context**: both seen while filming the README. A case an agent had taken, reassigned to another,
  went on naming the first as its owner: the second worked it and could neither set it pending nor
  resolve it without taking it first. And `@Name` typed without picking from the list was plain text:
  nobody was told, and nothing said so.
- **Decision (owner)**: when a case is routed, an **agent's** ownership moves with it — to the agent it
  is now with, or to nobody when it goes to the people — in the one statement that routes
  (`store/noc/routing.py::noc_case_assign`), so an assignment, a climb and a hand-over cannot differ.
  A **person's** never moves: they took the case, and an agent they ask for helps them.
- **Decision (mention)**: the server reads `@Name` as the mention it means when exactly one of those
  this author may mention has that name, whatever its case (`engine/noc/feed.py::resolve_typed`), for
  the console and for agents alike. A name nobody has, or two have, stays as typed and comes back in
  `mentioned.unmatched`, which the composer shows. The candidates are the author's own list, so a
  viewer who types an agent's real name learns nothing (#402).
- **Rejected**: restarting the take clock when a case changes agent — the NOC took it once, and handing
  it over is not a second wait for the customer.

# 523. The tiers are filters: the lowest takes a case first, a critical one starts at Tier 2

Release: v0.31.0

- **Context**: a new case went to any entry agent, whatever its tier, so a Tier 2 agent marked
  entry took minor cases beside Tier 1; and a case climbed the reporting chain to whoever was
  above, so a minor case reached Tier 4 and a Tier 1 agent reporting to Tier 3 skipped Tier 2.
- **Decision**: by priority, a start and a ceiling (`routing.START_TIER`, `CEILING_TIER`):
  minor and major start at Tier 1, critical at Tier 2; minor stops at Tier 2, major at Tier 3,
  critical at Tier 4. A queued case goes to the least loaded entry agent at the lowest tier from
  its start (for a critical one, anyone at Tier 2 and up when no entry agent is there) — none
  there, it waits for the people. A climb (its agent escalates, or its time runs out) goes to the
  next tier with someone at work — the holder's manager when the chart reaches it, else the least
  loaded there — never past the ceiling; past it, the NOC team. A case that turns critical while
  Tier 1 holds it climbs at the loop's next pass. Until it climbs a case is its tier's: a question
  for the tier above is a mention on the feed, not an escalation (the agents' rule 11 says so).

# 509. An agent's Markdown is drawn; the agent's page forecasts its month

Release: v0.31.0

- **Context**: models answer in Markdown, and an agent's last run and its feed posts showed
  `## Findings` and `**down**` as symbols. The agent's page showed this month's spend twice.
- **Decision**: `ui/app/markdown.js` draws the part of CommonMark an answer uses — headings,
  paragraphs, bold, italic, inline and fenced code, lists, quotes, a rule, links — as elements built
  through Preact: never `innerHTML`, no HTML passes through, a link only when `http(s)` or
  `mailto` and opened without a referrer. Run summaries and agents' feed posts use it.
- **Decision**: the side panel is the **month's forecast** at today's pace — the spend so far per
  day times the month's days — against the budget, with the day the budget would be reached; the
  strip above keeps what was spent so far.

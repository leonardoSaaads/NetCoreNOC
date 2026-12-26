# 490. Fewer words, aligned cards: the Overviews, an element, a person, an agent

Release: v0.31.0

- **Decision** (`views/parts/mwsummary.js`): *Planned work* counts from every live window (it read
  ten, so fifty planned read "10 scheduled"), shows the coming week as seven columns beside the next
  three rows and "and N more", and draws a sleeping moon when nothing is planned.
- **Decision** (`views/parts/pipeline.js`): the trap pipeline is a third of its height — one strip of
  tiles (each note is the tile's tooltip), the delay buckets as one segmented bar with only the
  buckets that hold traps named, and two short charts (throughput, backlog). The latency and
  KPI-miss charts are gone: the p95, target and limit tiles say it and change colour when it matters.
- **Decision** (`views/parts/models.js`): the ROC on the Overview draws no legend of its own — the
  score bars are the key, in the same colours — so its column is as tall as the two beside it.
- **Decision** (`views/parts/nedetail.js`): an element with no component learned gives the chart the
  whole row and says so in one slim line, instead of a half-width column holding one sentence.
- **Decision** (`views/parts/people.js`): one person in People & access has the shape of Your
  account — a header with the photo, name, `@username`, role and two-factor, then tabs: Profile,
  Access, Security (password, two-factor, delete).
- **Decision** (`views/parts/nocstart.js`, `engine/noc/overview.setup`): the NOC Overview's
  checklist card is replaced by three panels, as the Broker's first run: add a customer (and its
  device access), set up the agents (an AI provider, an agent or a team, an entry point), work the
  cases. `setup` gains `customer`; the panels go when every step is done.
- **Decision** (`views/parts/agentdash.js`): an agent's Overview is four numbers in one strip — runs,
  success, this month's spend, open cases — then two cards of one height: runs per day over the whole
  window as stacked columns (a day before it was hired is an empty slot) and its cases by priority
  and by status.
- **Reason**: each of these was reported as space without information or text in place of a reading;
  the facts are unchanged, only how much room they take and how they line up.

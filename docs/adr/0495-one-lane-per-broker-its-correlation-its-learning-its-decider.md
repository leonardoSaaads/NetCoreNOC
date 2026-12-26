# 495. One lane per broker: its correlation, its learning, its decider, its judge

Release: v0.31.0

- **Decision** (`engine/operate/lanes.py`): each broker has its own **lane** — the correlation
  window, recall, episodes and grouping; the learned class and element affinities; the lead
  precedence; the decider (`ScorerLifecycleMixin`, per lane) with the challengers' live shadow. So
  **no situation spans two brokers**, and each broker's grouping is what it would be alone (tested:
  the same fibre cut in two networks with the same addresses forms the same situations in each).
- **Decision**: shared on purpose — the trap catalogue (classes, names, severities, raise/clear
  pairs, state clears: every lane's `Learner` holds the Default's), the packaged league and its
  offline scorecards, the fail-safe formula, autonomy settings, the receiver, users and the audit.
- **Decision** (`engine/operate/league_loop.py`, `engine/model/site_labels.py`, `site_search.py`):
  the judge ranks the league **per broker on that broker's labels**; an admin may pin a member
  **for one broker** (`POST /api/decider` with `broker_id`) — model A in one network, model B in
  another; a site search trains on one broker's labels for it. `GET /api/decider`, `/api/judge`
  and `/api/search` take `broker_id`.
- **Decision** (`api/routes/lifecycle.py`): a manual merge of situations from two brokers is a 409.
- **Reason**: the precision lost when two networks taught each other is the reason for brokers;
  what a network does not own (the vocabulary of its traps) is still learned once.

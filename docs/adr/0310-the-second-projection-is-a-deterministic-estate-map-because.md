# 310. The second projection is a deterministic estate map, because the force graph cannot compare two elements

Release: v0.16.6

- **Decision** (decision 7): one more projection, not two — an **ordered grid, one cell per
  element**, cell area and tone following active alarms, sorted by load then by id. It is the
  Overview's network map and the Graph screen's second projection: one primitive in two places,
  which is decision 2's ceiling doing its job.
- **The question it answers that the first cannot**: *is this one element or the whole estate?* The
  force graph answers *which elements are related* and is the right drawing for that. It cannot
  answer this one for two independent reasons, and both are measured.
- **Measured — the radius saturates**: `min(24, 7 + 2.5 * sqrt(active_alarms))` reaches its ceiling
  at **47 active alarms** (F77 set that ceiling deliberately). On this corpus `127.0.0.1` carries
  **1 359** active alarms and `127.0.0.4` carries **501** — 2.7 times apart — and **both draw at
  exactly 24.0 px**. The one screen built to say which host is worst cannot distinguish them.
- **Measured — the layout is not deterministic**: node positions come from a force simulation with
  drag and a re-centring force, so two glances at an unchanged estate do not agree. The grid is a
  pure function of the payload, which is what lets an operator compare this morning with now.
- **Trade-off accepted**: the map shows adjacency of *load*, not of topology. It is labelled as
  such, and the affinity drawing stays where it is rather than being replaced.

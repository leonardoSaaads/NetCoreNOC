# 249. v0.16.0 is the situation lifecycle; the cartridge and archetypes each slip one

Release: v0.15.3

- **Decision**: the release table becomes `v0.16.0 = situation-lifecycle`,
  `v0.16.1 = visualisation-search`, `v0.17.0 = external-cartridge`, `v0.18.0 = archetypes`. The two
  briefs that claimed the old numbers are re-tagged in the same commit, and the table's size guard
  moves with them.
- **Reason**: the table said v0.16.0 was the external cartridge and the maintainer's v0.15.3 brief
  states, in its own release table, that v0.16.0 is the situation lifecycle and v0.16.1 is
  visualisation and search. **The contradiction was found by the guard**, not by reading: writing
  `docs/plans/v0.16.0-situation-lifecycle.md` — which Part IX of the brief requires — made
  `test_every_release_claim_agrees_with_the_roadmap_table` go red immediately, which is the fourth
  time that guard has caught a resequencing (#202 was the third). `cartridge.md` already argues it
  should slip, so slipping it is the documented direction rather than a new opinion.
- **Measured**: thirteen rows to fifteen. The resequencing changes no code and no schedule anyone
  had committed to — the table's own §"What this document does not decide" says none of these
  releases has a date.

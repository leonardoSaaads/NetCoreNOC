# 22. Migration `0003` is additive; the v0.2.0 alarm UNIQUE is kept for one version

Release: v0.1.0 – v0.4.0

- **Decision**: add the entity-based unique index beside the device-based one rather than replacing
  it. (v0.3.0)
- **Reason**: the additive path applies cleanly onto a populated database and avoids toggling
  foreign keys inside a migration. The two keys never conflict, because an alarm's instance always
  carries its entity's discriminator.

# 334. What the lab demonstrates that no gate could: the appliance learning a vendor's clears

Release: v0.17.0

- **Decision**: the scenario uses the **standard** `linkDown`/`linkUp` pair for the span and a
  **vendor** arc for the ONUs, deliberately, so one clears immediately and the other has to be learned.
- **Reason**: the span pair is in `known_oids.CLEAR_PAIR_SEEDS` (RFC 3418 / RFC 2863), so it clears on
  the first repair with nothing configured. The ONU pair is not bundled, and
  `learn.CLEAR_CYCLES_TO_LEARN = 2` means two full alternations before it is trusted — so cut and
  repair three times and the ONU alarms start clearing too. That progression *is* the product's thesis,
  and it is not visible in `make eval`, which replays each scenario once against a frozen baseline.
- **What it also fixes**: #314 recorded that **no shipped corpus scenario closes anything**, which is
  why severity is unknowable on the corpus. The lab closes 25 alarms per run. That does not make
  severity placeable — `SEVERITY_MIN_CLOSED = 50` is per NE and the lab is nowhere near it, and
  v0.17.0 deliberately does not lower it — but it is the first thing in this repository that generates
  alarm lifetimes at all, which is what v0.17.2's corpus work needs.
- **Trade-off accepted**: the first two cut/repair cycles leave ONU alarms active, which reads as a
  bug to someone who has not read the README. Stated there, in the table and in the scenario's own
  `notes`, because the alternative is a lab that fakes zero-configuration by configuring it.
- **Measured**: after three cycles, `edge` holds three `clear_pair` rows —
  `1.3.6.1.6.3.1.1.5.3 → …5.4` (bundled), `2011.6.128.1.1.2.2 → …2.4` and `1271.2.1.2 → …2.1.3`
  (both learned) — and every alarm is `cleared`, every situation `resolved`.

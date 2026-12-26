# 353. Class affinity may not link two elements the appliance knows nothing about

Release: v0.19.0

- **The measurement**: 70 independent card failures, four vendors, one situation holding all 140
  alarms; 492 of its 650 links carried by class affinity, 580 of them between different devices.
  F138 has the numbers.
- **The rule**: when the two alarms are on different network elements **and** `E` is exactly zero,
  the class term is withheld. `E > 0` means the pair cleared `MIN_EDGE_N` — the appliance has
  watched those two elements together enough times to trust the edge — and from there class
  affinity applies in full.
- **Why this is not a rule against cross-element correlation**: it closes only where the appliance
  has learned *nothing at all* connecting the two elements, which is where it would otherwise be
  inferring a relationship between devices from the shape of their alarms. `docs/correlation.md`
  already claimed this behaviour — *"two alarms group only when they are on the same network
  element and within about 21 seconds"* — which was true at cold start and stopped being true the
  moment `A` learned anything. The doc described the first hour; this makes it describe every one.
- **What it cost**: nothing measurable. All ten corpus scenarios are byte-identical on every
  metric, before and after.
- **Why v0.18.0 did not do it**: it measured exactly this and found it changed nothing, on a
  corpus whose scenarios have two to four elements. The gate's cost and its benefit are both
  invisible below about a dozen elements, and `docs/plans/releases.md` had already recorded that
  the corpus contains no scenario able to price it. Running an estate priced it.

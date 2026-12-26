# 475. The bundled pack pairs a vendor's fault with its recovery

Release: v0.31.0

- **Decision** (`ingest/trappack.py`, `ingest/known_oids.py`, `engine/operate/engine.py`): the
  vendors' own notification names in the bundled pack pair a fault with the recovery that clears
  it, inside one MIB module — `hwPortPhysicalDown` / `hwPortPhysicalUp`,
  `cienaCesPortNotificationPortSignalDegradeSet` / `…Clear`, `hwOpticalInvalid` / `…Resume`,
  `hwIfControlFlapSuppress` / `…Resume`: a recovery graded `cleared` whose name, with its last word
  swapped (`Up`→`Down`, `Clear`→`Set`, `Resume`→`` ``, `Resume`→`Suppress`…), names a fault of
  the same module that is not itself a recovery. Kept only when unambiguous (a fault two
  recoveries name — Huawei's `hwCssLinkDown` — is left to alternation): 1 437 pairs. They are
  registered as the standards' `linkDown` / `linkUp` already were, the first time either side is
  seen, after the standards; everything else is still learned from two alternations on one port.
- **Reason**: in the lab every vendor recovery became an **active alarm of its own**, graded
  `cleared`, beside the fault it ended, until that port had alternated twice — a Ciena port's
  `PortUp` sat on the Broker as an active "CLEARED" alarm and its situation stayed live. The names
  are public data the appliance already ships, as the standards' pair is.

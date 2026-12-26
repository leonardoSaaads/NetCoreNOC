# 286. A declaration asserts nothing about a grouping

Release: v0.16.3

- **Decision** (decision 7): no declaration — name or severity — produces a training row, and
  `PREREGISTRATION-0.16.0.md` §2's gesture-to-assertion map is **unamended**.
- **Reason**: a name is not a claim about which alarms belong together, and a severity is a claim
  about a *kind of trap* rather than about a *link*. Part VIII's rule resolves the ambiguity the
  same way, and the conservative reading costs nothing that a later release cannot add.
- **Trade-off accepted**: the appliance learns nothing from an operator's severity, which is a real
  loss and the right one — the alternative is inventing an assertion the preregistration never
  declared, which is the failure mode that document exists to prevent.

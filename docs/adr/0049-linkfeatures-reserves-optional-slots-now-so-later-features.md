# 49. `LinkFeatures` reserves optional slots now, so later features are a minor bump

Release: v0.6.0

- **Decision**: carry seven `| None` fields, unused today. **Adding an optional field is a minor
  bump; changing or removing one is a major bump**, and a configuration whose declared major version
  the running code does not support is refused at activation. (v0.6.0)
- **Reason**: without the reservation the first real extension is a breaking change that would
  strand exactly the customer-supplied scorers the seam exists to enable.

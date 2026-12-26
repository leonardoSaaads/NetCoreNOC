# 341. Provenance is a first-class field, and `vendor_scaled` is not reused

Release: v0.17.1

- **Decision** (decision 4): `severity_census` gains a `provenance` breakdown naming
  `declared`, `standard` and `learned` separately, and the wire keeps carrying **ranks**, with
  `format.js` owning every displayed name (#312). `vendor_scaled` is untouched.
- **Reason**: `vendor_scaled` already means *a rank above `VOCAB_MAX_RANK` from a vendor's own
  numbering* (F99). Overloading it to mean *"placed from a vendor table"* would give one key two
  meanings across two releases, which is how two surfaces come to disagree about the same alarm —
  the exact failure #312's rank-not-name rule exists to prevent.
- **Trade-off accepted**: the census payload grows. It is aggregate counts, not rows.
- **Measured**: before this release, `severity` on `/api/stats` read
  `{active: 12, placed: {}, unplaced: 12, vendor_scaled: 0, declared: 0}` on a 14-cycle lab.

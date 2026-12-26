# 266. The search is a parameter on the route that already lists situations

Release: v0.16.1

- **Decision**: `GET /api/situations?q=` rather than a `/api/search`. The match is a **query**
  filter in `store._search_clause`, over the operator's name, the derived name, the device
  address, the device label, the trap OID, the class name and the alarm instance.
- **Reason**: the answer is a list of situations, scoped and shaped by rules this handler already
  applies. A second route would have had to restate the scope predicate, the redaction, the
  `LIMIT`-after-filter rule and the shaping pass — four chances to disagree with the listing about
  what a principal may see. A client-side filter was the other alternative and cannot work: the
  device, the OID and the instance are on the **detail** payload, and what is not loaded cannot be
  searched however clever the predicate.
- **A field is matched only where the requester would be shown it**, and the gate is derived:
  `shaping.sees_raw_addresses` reads `FIELD_RULES["ip"]`, so below editor the raw address and the
  derived name are not in the predicate at all. Matching them would let a viewer confirm by typing
  what the console coarsens on the way out — the shaping axis undone through a text box, which is
  a different failure from the scope one and needs its own guard.
- **Trade-off accepted**: a viewer cannot search by address, and there is no message on screen
  saying why. Stated in the empty state's *"only the ones your account is shown"* rather than as a
  per-field explanation, because naming which fields were withheld would itself describe the
  policy to someone the policy applies to.
- **Measured**: the two refusals are demonstrated red with controls in `tests/test_search.py` —
  a scoped editor finding a hidden member's device, and a viewer finding a coarsened address —
  each beside a principal who legitimately finds the same situation.

# 342. F123 is recorded and NOT fixed here

Release: v0.17.1

- **Decision**: the entity discriminator promoting the ITU perceived-severity column is **F123**,
  recorded with its evidence and left unfixed.
- **Reason**: the fix is one entry in `varbind_profile._SKIP_OIDS` — a list whose comment already
  reads *"standard framing varbinds are never entity discriminators"*, so the mechanism is present
  and the defect is that this field is not in it. But keying the skip on an OID needs the OID I
  cannot cite (#337), and keying it on the **value vocabulary** disqualifies varbinds in the shipped
  corpus: **2 338 corpus varbind instances carry X.733 tokens**, so entity inference on the corpus
  would move and `make eval` with it. That breaks prime directive 5 in a release whose whole claim is
  that the gate did not move.
- **Trade-off accepted**: the lab keeps inventing entities named `critical`, `major` and `minor`, and
  keeps collapsing six ONUs into one alarm row. That is severe and it is in the finding, at the top.
- **What a later release needs**: a pre-registration, because it changes entity inference and
  therefore what the promotion metrics are computed against (Appendix C, (c)).
- **Measured**: entity rows 3-6 on NE 1 have `key_source = 1.3.6.1.2.1.118.1.2.2.1.4` and keys
  `cleared`, `critical`, `major`, `minor`. The alarm row with id 28 shows `instance='major'`, `count=6` — six
  distinct ONUs in one row.

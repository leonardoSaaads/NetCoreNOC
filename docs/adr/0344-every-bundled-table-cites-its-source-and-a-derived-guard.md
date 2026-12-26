# 344. Every bundled table cites its source, and a derived guard enforces it

Release: v0.17.1

- **Decision**: `ingest/known_oids.py` gains **one** `BUNDLED_SOURCES` mapping, keyed by table name,
  naming the standard or registry behind every public-data table it ships. `tests/test_known_oids.py`
  **derives the set of tables from the module** and asserts each has a non-empty entry — and that the
  mapping cites nothing that is not a table.
- **Reason**: #337 closes the dishonesty for `SEVERITY_VOCAB`. Written as a list of the tables anyone
  was thinking about, the guard would have covered exactly that one. Derived, its first run named
  four more — `IANA_ENTERPRISES`, `STANDARD_TRAPS`, `WELL_KNOWN_VARBINDS` and `CLEAR_PAIR_SEEDS` —
  all shipping public data with the citation in a comment or nowhere. This is the repository's
  recurring defect class (F92, F98, F112, F113, F114, F121) caught before it shipped, not after.
- **Why a constant and not a comment**: a comment cannot be shown to an operator asking which
  standard a `standard` severity came from, and no guard can read one. The release's rule is *name
  the source*, and a source the appliance cannot quote is not one.
- **Why one mapping and not five constants**: the first shape was `<NAME>_SOURCE` per table. That is
  five names in the module, five lines in `vulture_allowlist.py`, and a sixth of each to remember
  when v0.18.0 adds a table — the same growing hand-written list the guard exists to replace. Folded
  into one mapping it is **one** allowlist line, fixed, and adding a table requires no edit to any
  list: the guard simply fails until its citation is written.
- **Trade-off accepted**: `STANDARD_TRAPS`' citation names four documents for six OIDs, which is
  verbose. Citing them as "RFC 3418" would have been one line and wrong about three of the six:
  linkDown/linkUp are RFC 2863's and egpNeighborLoss is RFC 1213's, sharing the subtree but not the
  defining document.
- **Not re-verified**: `IANA_ENTERPRISES`' citation says in its own text that the rows were not
  checked against the registry for this release — `www.iana.org` answers 403 to this build
  environment's egress proxy. The citation says where a reader checks; it does not claim anyone here
  did.
- **Nothing in `src/` reads it yet.** The console's source line is the reader it is for (V.4), so it
  carries one `vulture_allowlist.py` entry until then, with that stated in the entry.
- **Demonstrated red**: a bundled `PON_ONU_STATES` table added with no citation fails the guard by
  name.

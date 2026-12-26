# 384. OID matching is on arc boundaries, in one place

Release: v0.22.0

- `known_oids.under_subtree(oid, root)` is `oid == root or oid.startswith(root + ".")`, and
  `known_oids.ancestors(oid)` walks upwards by whole arcs. The maintenance-window rules and the
  catalogue both use them; `engine/mw/rules.py` re-exports rather than redefines.
- **The mistake has no code path**: a rule on `…2011.1.2` covers `…2011.1.2.1` and can never cover
  `…2011.1.12`. `tests/test_catalogue.py::test_a_branch_rule_stops_at_an_arc_boundary` is the guard,
  and dropping the dot turns it red.
- **The branch browser** (`GET /api/catalogue/tree`) lists children by the next arc, and at the
  enterprises root lists every IANA vendor the appliance knows, so a rule can be placed on a vendor
  before a single trap from it has arrived.

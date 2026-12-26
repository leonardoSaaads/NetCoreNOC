# 283. Severity is declared per class, with the key already wide enough for the refinement

Release: v0.16.3

- **Decision** (decision 4): `label` gains `qualifier TEXT NOT NULL DEFAULT ''` and its primary key
  becomes `(kind, target_id, qualifier)`. A severity declaration is
  `kind='severity', target_id=<class id>, qualifier='', label=<vocabulary token>`.
- **How class + varbind arrives without a second migration**: the later release writes
  `qualifier=<varbind OID>` into the column and the key that already admit it, and the read becomes
  *longest matching qualifier wins* — code, not schema. Nothing is repurposed: `''` means
  *"the whole class"* today and still means it then.
- **Reason the value is a vocabulary token and not a rank**: `known_oids.severity_rank(token)` is a
  pure function, so `0008` says derive it. It also means a declared severity can never land outside
  the five rendered bands, which is the half of F99 a declaration is allowed to solve.
- **Trade-off accepted**: SQLite cannot widen a primary key in place, so `0016` rebuilds `label`
  (create, copy, drop, rename). It is additive in effect — every existing row survives with
  `qualifier=''` — and it is the one table in the schema small enough for that to be free.

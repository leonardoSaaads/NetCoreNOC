# 369. An OID rule matches on arc boundaries and says where it looks

Release: v0.21.0

- **Arc boundaries, never string prefixes** (II.3). A rule for `…1.1.1.1` must admit `…1.1.1.1.4.2`
  and must **not** admit `…1.1.1.10`, which `startswith` does: the tenth column of a table is not a
  member of the first column's subtree. :func:`under_subtree` is the whole fix —
  `oid == root or oid.startswith(root + ".")` — and the prefix match is run as a standing injection
  rather than described.
- **Trap-OID or varbind, and the rule carries which** (`MatchOn`). `trap` matches `snmpTrapOID.0`,
  which is what an operator means by *"only link traps"*. `varbind` matches any varbind OID the
  trap carries, which is what they mean when the subtree is a **table column** — the maintainer's
  arc is shaped like `…Entry.column` under Huawei's `hwEntityMIB` and its further arcs read as
  instance suffixes, so the example is expressed with `varbind`.
- **Explicit per rule rather than guessed per estate.** A default that matched both would admit
  traps the operator did not ask for; a default that matched only the trap OID would silently do
  nothing for the maintainer's own example. Neither is a failure an operator can see.

# 397. A maintenance window discards what it covers; reporting what outlived it is opt-in

Release: v0.24.0

- **Supersedes the default of #371 and #388.** The maintainer set up a test window, sent traps,
  and saw no situations during it — then one alarm per trap when it closed. That is the ledger doing
  what #371 designed, and it is the wrong default: the purpose of a window is that what it covers is
  not processed, unless the operator wrote a rule (severity, time slot or OID subtree) saying so.
- `ledger_enabled` now defaults to **off** (API and form). A window created without it discards
  what it suppresses, during and after. Existing windows keep the value they were saved with.
- **Opted in, it reports one fact about one window**: everything it saw raised and never cleared
  surfaces as the members of **one situation** for that window, not one situation per fault.

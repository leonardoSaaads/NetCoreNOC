# 373. D3 slips to v0.21.1 rather than shipping below II.6's bar

Release: v0.21.0

- **Part VII permits exactly this** — *"if D3 cannot ship at the quality II.6 defines, it moves to
  v0.21.1 with a written plan, and the report says so on its first page"* — and it does; see
  `HANDOFF.md` §1.
- **II.6 calls polling a security surface and sets a minimum**: credentials never in the database
  in the clear, SNMPv3 where the element offers it, a bounded target set, a rate ceiling that
  cannot be raised by a request, and every read audited. That is a credential-handling design, not
  a feature flag, and the release's own scope order puts it behind the analysis.
- **What ships instead is not nothing**: #371's ledger closes the gap that mattered — a fault
  outliving its window surfaces — and does it without a credential. The poll was corroboration.
- **The placeholders are removed, not left.** `poll.read` and `poll.write` and the
  `poll.target.update` audit action are deleted from this release: a capability with no route
  behind it is a promise of a feature nobody built, which `ui/app/registry.js` already refuses for
  screens on the same ground. `engine/mw/ledger.py`'s claim that a poll reading attaches to a
  surfaced alarm is corrected to the future tense it actually holds.

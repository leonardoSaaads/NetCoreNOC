# 216. The smallest agent is nine modules, and eight of them are one subtree

Release: v0.15.1

- **Decision**: named, not built. A `zabbix-agent`-shaped collector would be
  `ingest/{receiver,events,known_oids}.py` plus `crosscutting/{settings,logsetup,runtime}.py`, a
  transport, and — if it is to say anything about what it collected —
  `engine/correlate/{varbind_profile,varbind_accum}.py`. (v0.15.1)
- **Reason**: the release owes the agent one thing — not to make it awkward — and #207 answers it
  for free: `ingest/` imports nothing above it, so *"just the wire parser"* is a directory.
- **The finding, for whoever builds it**: `store.py` imports `events` and `known_oids`, so the
  vocabulary an agent would share is **already below the data layer** — a shared package boundary
  rather than a copied protocol, and that choice is therefore still open. The two profiler modules
  are the part that is *not* a subtree: they sit in `correlate/`, which an agent would not have.

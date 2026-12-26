# 352. The trap path's bytes are unpinned; its behaviour is asserted instead

Release: v0.18.0

- **What went**: `TRAP_PATH_HASHES`, `TRAP_PATH_BODY_HASHES`, their two tests and the shared
  import-stripping helper — 173 lines pinning five modules against v0.13.0.
- **What they were protecting**: the ingest path from being edited casually by a release with no
  business in it. Right while each release had a narrow theme it could be held to; the v0.18.0
  brief withdraws it in terms — *"its bytes are no longer frozen"*.
- **Why a hash was the wrong instrument anyway**: it could not distinguish a comment fix, an
  import reordering and a blocking `open()` on the per-packet path. All three were one event, and
  the remedy for all three was "recompute the hash" — which this file already says of
  `SRC_TREE_DIGEST` is how a pin absorbs whatever came with the change.
- **What replaces it**: a guard that reads `receiver.datagram_received`'s AST and fails on an
  `await`, an `async with`, a lock acquisition or an I/O call, plus
  `test_the_hot_path_guard_can_actually_fail`, which constructs each offence and requires it to be
  reported. This is not a new self-imposed rule: it is the one constraint the brief keeps, written
  as a test for the first time. *"Ingestion is sacred"* was a sentence in a document and a hash of
  a file, and no test anywhere checked that the path does not block.

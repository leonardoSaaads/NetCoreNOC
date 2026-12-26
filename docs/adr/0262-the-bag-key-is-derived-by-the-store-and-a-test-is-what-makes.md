# 262. The bag key is derived by the store, and a test is what makes that safe

Release: v0.16.1

- **Decision**: `store.add_feedback` computes `bag_key` itself from `situation_alarm` rather than
  taking it from the caller, so `engine/operate/engine.py` is **byte-identical** and its
  `COHESION_EXEMPT_CEILING` of 545 is untouched.
- **Reason**: the alternative was to read the bag in `apply_feedback` before the insert and pass
  the digest down, which costs two lines in the one file this project has agreed to keep readable
  in a single pass (#121, #108) and would have needed a ceiling raise. The identity of a bag is a
  fact about stored membership, which is this layer's own subject; the *observation* of a bag —
  order included — stays the engine's.
- **The compensating control, because a ratchet without one is a comment**: `feedback_member
  (source='server')` is written by the engine from `capture.server_bag`, which prefers **engine
  state** for a live situation, while the key comes from the store's own table. "They can never
  disagree" is therefore a claim, and `tests/test_bag_identity.py::test_every_labels_key_is_the_
  set_digest_of_its_own_recorded_snapshot` asserts it over the real HTTP write path on bags the
  correlator formed. If the two readings ever diverge, that test — not a production number — is
  what says so.
- **Trade-off**: one extra `SELECT` per verdict on the HTTP write path. Accepted: it is thousands
  of times rarer than the ingest path, and the alternative was inferring the schema from an
  exception on the same path (see #263).

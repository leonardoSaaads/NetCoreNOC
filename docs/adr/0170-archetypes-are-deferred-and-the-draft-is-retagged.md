# 170. Archetypes are deferred and the draft is retagged, not deleted

Release: v0.12.0

- **Decision**: archetypes move down the chain. (v0.12.0)
- **Reason**: per-archetype weights mean splitting an already-insufficient corpus `k` ways. **A
  corpus that cannot decide one comparison cannot decide `k` of them, and dividing it makes every
  arm worse.** That is the measurement four consecutive releases returned, not a scheduling
  preference. Deleting the draft is refused because its analysis is *correct* and starts from
  exactly this fact.

# 184. The chain is resequenced: the model family first, the cartridge after

Release: v0.14.0

- **What measurement changed**: `seal.spend()` has existed since v0.10.0 with a query count of **0**
  — not by discipline, but because the branch that calls it is unreachable on this corpus.
  Reproduced with a control corpus returning non-zero through the same code, so the zeros are
  properties of the corpus rather than of the query. **The project has never observed a promotion
  happen.**
- **Decision**: the model family first. (v0.14.0)
- **Reason**: shipping the cartridge alongside four new model kinds puts two unrelated risks in one
  release, where a failure in either contaminates the evidence for the other. **Driving the chain
  end to end costs no new process, no new dependency and no new trust surface**, and it means the
  cartridge arrives at a gate that has been watched to open.

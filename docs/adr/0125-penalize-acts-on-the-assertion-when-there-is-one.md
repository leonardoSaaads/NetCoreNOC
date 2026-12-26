# 125. `penalize` acts on the assertion when there is one

Release: v0.9.1

- **Decision**: penalise the asserted pairs, not the whole bag. (v0.9.1)
- **Reason**: leaving it alone is the smaller diff and still wrong — the product would **collect a
  better signal and knowingly act on the worse one**, un-learning thirty-six pairs when the operator
  contradicted fourteen.

# 162. The audit catalog reopens for exactly the actions this release makes possible

Release: v0.11.0

- **Decision**: promotion applied, promotion refused, and — because this release makes the seal
  **spendable for the first time** — seal construction and seal spend. (v0.11.0)
- **Reason**: a promotion is a governed operator act with a before and an after; recording it
  elsewhere would make the swap the one admin action not hash-chained. Opening it wider is refused
  on the project's own rule — **ambiguity about scope resolves to the smaller theme** — and a
  release that closed unrelated gaps because it had the file open would be sizing its work by
  convenience.

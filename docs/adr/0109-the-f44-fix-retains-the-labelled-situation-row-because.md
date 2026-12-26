# 109. The F44 fix retains the labelled `situation` row, because the foreign key is restricting

Release: v0.8.1

- **Decision**: retain the row itself, not its members and not its links. (v0.8.1)
- **Reason**: a migration is forbidden in a patch and would weaken the constraint that made the
  defect *detectable*. Retaining everything keeps a labelled storm's 501 member rows forever,
  turning a data-loss fix into a disk-growth bug. **One row per label** is bounded by the rarest
  event in the system and keeps the label interpretable.

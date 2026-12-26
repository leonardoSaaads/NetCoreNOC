# 71. No foreign key on `label` in a patch release

Release: v0.7.1

- **Decision**: close the write primitive, remove the orphans, leave the structural fix to a release
  that can carry a table rebuild. (v0.7.1, F37)
- **Reason**: a rebuild inside a security patch runs against every operator's populated database, is
  the one class of migration that can lose rows, and would make the diff unreviewable — which is the
  whole value of a security patch. Still open.

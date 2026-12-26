# 160. Three tables, three responsibilities: the artefact, the event, and the retune

Release: v0.11.0

- **The three refutations of reusing the existing table, independent of each other**: its columns
  are the additive scorer's, all `NOT NULL`; a fitted challenger is **rejected by the validator** in
  four places, and the threshold cannot be negotiated because `0.0` means *"link everything"* to one
  kind and *"the neutral point"* to the other — **the same number means opposite things**; and a
  provenance column would be `NULL` on every manual retune, meaning both *"a human retuned this"*
  and *"the provenance is missing"*.
- **Decision**: three tables. (v0.11.0)
- **Reason**: the artefact and the event have different cardinalities and lifetimes — one model
  version may be **proposed many times and refused many times**, and a refused promotion must leave
  a row.

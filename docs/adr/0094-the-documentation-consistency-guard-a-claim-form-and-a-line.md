# 94. The documentation-consistency guard: a claim form, and a line between live docs and records

Release: v0.7.4

- **Decision**: one release table as the single source of truth; a machine-readable marker for what
  a release *is*; the existing tag convention for what an *element* is planned for; and a document
  making a claim may only tag elements for its own release. (v0.7.4)
- **Reason**: a prose-scanning guard fires on prose and misses claims, so it gets deleted. A marked
  form is checkable without reading English, and putting the truth in one table makes a disagreement
  arithmetic rather than interpretation. A narrow enumerated check is kept as the **belt** and
  labelled as such, because the failure that actually happened was in untagged prose.
- **The exclusion of records is the guard's biggest risk**, so the excluded set is itself asserted
  by a test rather than merely defined.
- **The first version was wrong, and that is recorded rather than fixed silently**: scanning raw
  lines caught 11 occurrences in 5 files and **missed 7 of the 11 enumerated phrasings**. A guard
  that catches less than the enumeration it was built from is not yet the guard.

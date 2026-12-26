# 65. A write is inside the perimeter or it is a defect, and it denies through the *existing* 404

Release: v0.7.1

- **Decision**: reuse the listing predicate rather than restating it. (v0.7.1, F34)
- **Reason**: one scope decision site. Reusing the listing predicate makes it impossible for the
  read and the write to disagree about what *"yours"* means; a second copy would drift
  one-directionally and silently. Denying through the existing 404 gives *out of scope* and *no such
  thing* the same status, body and timing by construction — #60 applied to writes.

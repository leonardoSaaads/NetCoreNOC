# 165. `evaluation_folds.py` is split out, by size, onto a real seam

Release: v0.11.0

- **Decision**: split. (v0.11.0)
- **Reason**: trimming docstrings was tried first and abandoned honestly — the module reached 415,
  still over, and going further would have meant deleting *claims*. **Deleting the reasoning to
  satisfy the size guard is the size guard doing harm.** The two halves answer to different
  specifications and were built in different phases against different gates. **Size first, and the
  seam it landed on happened to be real.** No abstraction is introduced: the same two functions, one
  import, no registry.

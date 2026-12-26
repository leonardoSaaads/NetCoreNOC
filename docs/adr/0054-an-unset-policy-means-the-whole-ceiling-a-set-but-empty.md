# 54. An unset policy means the whole ceiling; a set-but-empty policy means nothing

Release: v0.7.0

- **Decision**: the absence of a subject row and a subject row with an empty set are different
  statements, stored differently. (v0.7.0)
- **Reason**: this is what makes empty-policy parity **structural** rather than a special case
  sprinkled through the resolver. An admin who deliberately grants a principal nothing must get
  nothing, not everything.

# 39. Extend the legacy env-alias deprecation window by one release

Release: v0.5.0

- **Decision**: keep the aliases and their warning; move the removal target. (v0.5.0)
- **Reason**: removing a still-warned compatibility path inside an organisation release is exactly
  the unrelated breaking change that release exists to avoid. It is a non-removal — strictly more
  compatible than the alternative.

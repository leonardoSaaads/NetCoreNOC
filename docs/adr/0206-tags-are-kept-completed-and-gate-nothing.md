# 206. Tags are kept, completed, and gate nothing

Release: v0.15.0

- **Decision**: keep every existing tag, ship the three missing ones in the delivered `.git`, and
  stop treating a tag as a precondition for anything. The recovery procedure becomes three commands
  in `CONTRIBUTING.md`.
- **Reason**: a tag is a convenience for finding a release. Nothing in `make qa`, the promotion gate
  or the pre-registration guards reads one, and the one that carried real evidence —
  `v0.14.0-gate0`'s message — carries it in the annotation, which travels with the tag object.

# 99. The UI changes are verified by source inspection plus a written manual protocol

Release: v0.7.5

- **Decision**: no JavaScript runtime; a written, executed manual verification instead. (v0.7.5)
- **Reason**: adding one would be the largest dependency decision since v0.2.0, taken inside a patch
  release, to test three lines — and the build container happened to carry `node` while CI and a
  maintainer's machine did not, so a test written against it would be green only on the machine it
  ran on, which is worse than no test. **Honesty about what a test proves outranks a green suite.**
  Superseded in v0.12.0 by #167.

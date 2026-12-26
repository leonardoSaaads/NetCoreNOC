# 299. Bug 2 is a family, and the guard is narrow on purpose

Release: v0.16.4 · F110

- **Decision**: one guard, matching **prose followed by an inline element across a newline** —
  Bug 2's exact shape — and deliberately *not* matching element-to-element, which is textually
  identical and usually correct.
- **Reason**: `htm` drops a whitespace-only run between a text node and an element. Scanning for
  the shape found three more instances beyond the reported one, two pre-existing on Settings and
  the audit screen, and **one written by this release** in the timeline's own new zone caption —
  three commits after repairing Bug 2. That is the measurement of how easy it is to write.
- **Why not the wider rule**: twenty element-to-element sites exist and nineteen are correct,
  because the container is a flex row whose `gap` separates them. A guard flagging those would be
  noise, and noise is how a guard stops being read — which is the failure F92, F98 and F103 each
  arrived at by a different route.
- **Measured**: 4 sites repaired, 20 element-to-element sites left alone, 0 false positives. The
  control is `views/parts/model.js:136`, whose template shape is identical and whose rendering is
  correct because the next span's own text starts with a space.

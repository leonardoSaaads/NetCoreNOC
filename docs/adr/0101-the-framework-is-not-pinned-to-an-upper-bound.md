# 101. The framework is not pinned to an upper bound; the representation change is detected instead

Release: v0.7.5

- **Decision**: detect, do not pin. (v0.7.5)
- **Reason**: a pin freezes a representation; the test **notices** when it changes, and that is the
  guarantee that was missing — a pinned project upgrading a year later meets the identical silent
  widening the moment it lifts the pin. Detection also fails on the day of the upgrade, naming the
  new class, which is when the information is worth most. **The honest limit**: it detects a change
  in the *shapes* produced, not in what an existing shape *means*. Still open.

# 100. The documentation guard's inline-code strip is dropped, not narrowed

Release: v0.7.5

- **Decision**: remove the regex. (v0.7.5)
- **Reason**: the docstring claimed the strip was what made the convention work. The convention is
  the **opposite**: the backticked form is *the* way to tag an element, so the strip did not filter
  historical mentions, it filtered live ones. **Measured: 15 of 48 tags visible, 31 %**, with five
  of the eight tag-carrying documents entirely invisible — including the release's own
  specification. The guard written to stop the repository contradicting itself contained that
  contradiction.

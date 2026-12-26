# 163. No UI in v0.11.0, and the reason is a measured defect rather than a preference

Release: v0.11.0

- **Decision**: not a button, not a field, not a string. (v0.11.0)
- **Reason, and the halves compound**: the audit catalog is reopening in the same release, so
  changing the frozen record *and* the surface a human acts through means a defect in either is
  diagnosed against a moved reference. And **the v0.7.5 defect is the most expensive in this
  project's history — a click gesture in a UI no test executes.** A mis-click that swaps the
  correlator is that failure with a larger consequence: the earlier one lost annotations, this one
  changes every subsequent grouping.

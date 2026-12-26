# 228. d3 loads when the graph does

Release: v0.15.2

- **Decision**: the classic `<script src="/vendor/d3.v7.min.js">` leaves `index.html`; the two views
  that use d3 request it on mount by appending a same-origin `<script>` and awaiting it. The asset
  is still vendored, still checksummed, still licensed, still loaded from `'self'`.
- **Reason**: the standing v0.13.0 decision was *keep d3*, and that stands — writing a force layout
  is not this release's work. What was never decided is that **every** screen should pay for it.
  This is the third option the brief offers: make the cost visible by making it fall where it is
  incurred. The CSP is untouched: `script-src 'self'` permits a same-origin element, and no inline
  script is introduced.
- **Measured**: 279 706 bytes, 22x the two framework assets combined, on every cold load of all 17
  screens; `typeof globalThis.d3 === "object"` on every view in the browser drive. Two of the 17
  use it.

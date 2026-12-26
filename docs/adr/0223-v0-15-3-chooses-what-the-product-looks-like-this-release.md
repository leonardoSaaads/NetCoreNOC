# 223. v0.15.3 chooses what the product looks like; this release only fixes what is broken

Release: v0.15.2

- **Decision**: no type scale, no spacing rhythm, no palette, no icon family, no rewritten prose.
  This release changes presentation only where the current presentation loses information or
  misstates a fact — a clipped label, a caption describing an encoding that is not there.
- **Reason**: repairing four defects and choosing an identity are different jobs and doing both
  means neither is reviewable. The rule that decides the boundary in a hard case: **ambiguity about
  whether a change is presentation or identity resolves to identity**, and it waits.
- **Measured**: `style.css` is 544 lines with **three** `@media` blocks, not the four
  `plans/v0.15.2-console.md` §2 states — one system-preference, one layout breakpoint, one
  reduced-motion. The fourth occurrence is inside a comment.

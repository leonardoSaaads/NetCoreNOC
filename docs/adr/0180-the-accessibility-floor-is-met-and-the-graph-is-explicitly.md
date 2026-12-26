# 180. The accessibility floor is met and the graph is explicitly excluded

Release: v0.13.0

- **Decision**: meet the floor for the whole console; give the graph and the timeline a label and a
  **text equivalent** rather than ARIA semantics. (v0.13.0)
- **Reason for the exclusion**: an accessible force-directed graph is genuine work, and doing it
  badly produces a worse experience than a clear pointer to the text equivalent. **An accessibility
  claim that overstates is worse than none.**

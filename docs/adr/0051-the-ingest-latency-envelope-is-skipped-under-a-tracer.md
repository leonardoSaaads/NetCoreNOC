# 51. The ingest-latency envelope is skipped under a tracer, not widened

Release: v0.6.0

- **Decision**: skip the wall-clock bound when a line tracer is active, with the measurement written
  into the test. (v0.6.0)
- **Reason**: the **unmodified previous tree** breached the same bound under coverage and passed
  without it, so the breach is a property of the tracer. Widening a threshold to match a number
  rather than because the system changed silently weakens it for the untraced runs where it measures
  something. Zero trap loss stays unconditional.

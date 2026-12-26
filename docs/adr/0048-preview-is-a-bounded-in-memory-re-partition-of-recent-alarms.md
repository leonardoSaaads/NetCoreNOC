# 48. Preview is a bounded in-memory re-partition of recent alarms, not an `eval/` run

Release: v0.6.0

- **Decision**: at most 5 000 recent alarms through the engine's own correlator in read-only mode,
  bounded by an alarm cap **and** a wall-clock budget, importing nothing from `eval/`. (v0.6.0)
- **Reason**: running the corpus harness would make a dev harness a runtime dependency of the HTTP
  surface and answer the wrong question — corpus behaviour, not *this operator's*. The learned
  matrices are held fixed because they are an input to a what-if, not an output. Preview reflects a
  recent window, so it is directional rather than exhaustive, and says so.

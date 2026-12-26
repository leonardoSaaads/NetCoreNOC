# 121. `maintenance_loop` moves out of the engine; the base gains one declaration

Release: v0.9.0

- **Decision**: move the loop, keep `maintenance()` itself. (v0.9.0)
- **Reason**: raising the ceiling a second time in three releases is how a ratchet becomes a
  comment. This does not re-litigate #90 — that measurement was about `maintenance()`, and **it does
  stay**. The loop was kept beside it on the weaker ground of being *"six lines whose whole body
  calls maintenance"*, and that is no longer true: its body now sequences two activities with
  **different lock disciplines**.

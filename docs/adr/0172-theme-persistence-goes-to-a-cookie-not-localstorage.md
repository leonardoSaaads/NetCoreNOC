# 172. Theme persistence goes to a cookie, not `localStorage`

Release: v0.12.0

- **Decision**: a cookie carrying a theme name from a closed set and nothing else. (v0.12.0)
- **Reason**: `localStorage` is not available — the F2 guard's value comes from being an absolute,
  and that shape stops working the moment it acquires a carve-out. A server-side preference is
  correct and too expensive for a display setting. An unrecognised value falls back to the system
  preference, and the cookie is **not** `HttpOnly`, which is why it may never carry anything whose
  disclosure matters.

# 46. Parameter bounds reject the degenerate, not merely the out-of-range

Release: v0.6.0

- **Decision**: named constants with a rationale each, plus a **reachability rule** — the threshold
  must sit a margin below the maximum achievable score and strictly above zero. One validation
  function; an invalid set is a 4xx that is never stored. (v0.6.0)
- **Reason**: a too-tight bound costs a little tuning range; a too-loose one lets an admin shatter
  or collapse every incident on a production NOC. Preview is a *warning* control, so the store must
  refuse the shape that cannot be right.

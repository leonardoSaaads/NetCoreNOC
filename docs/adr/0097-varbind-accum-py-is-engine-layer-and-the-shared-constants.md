# 97. `varbind_accum.py` is engine layer, and the shared constants move with the classes

Release: v0.7.4

- **Decision**: engine, not cross-cutting; four constants move, and the old module imports them
  back. (v0.7.4)
- **Reason**: cross-cutting means *no layer's private concern; every layer's concern*, and an
  accumulator for varbind statistics is a domain concept with one consumer — classifying it
  cross-cutting would have failed the *cross-cutting imports only cross-cutting* check, which is
  what the guard is for. The constants move because leaving them would create a circular import:
  **the import graph decides rather than taste.**

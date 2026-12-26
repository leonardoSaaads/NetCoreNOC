# 210. Two levels of nesting, and the guard says two rather than one

Release: v0.15.1

- **Decision**: `MODULE-ARCHITECTURE` §9's *"one level of nesting, where earned. Never two"* becomes
  **two, where earned; never three**, and `test_the_package_is_at_most_one_level_deep` is renamed and
  re-pinned to match. (v0.15.1)
- **Reason**: the second level is exactly what #207 buys, and it is bounded by the same word —
  *earned*: level one is the layer, level two is the domain, and there is no third thing a path is
  allowed to say. Leaving the guard at one and exempting the tree would make the rule a comment.
- **Note**: v0.15.1's brief states no such guard was found. It exists, at
  `tests/test_architecture.py`; the rule it enforces is what made this a decision rather than an
  oversight.

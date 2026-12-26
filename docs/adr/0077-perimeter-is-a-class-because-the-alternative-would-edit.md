# 77. `Perimeter` is a class, because the alternative would edit the handlers

Release: v0.7.2

- **Decision**: a class holding the four pieces of state, with attribute rebinding as the only
  permitted edit. (v0.7.2)
- **Reason**: free functions change every call site, touching all forty handlers and forfeiting the
  parity proof that is this release's most valuable artefact. The cost is named honestly:
  `Perimeter` is now constructible outside the app factory.

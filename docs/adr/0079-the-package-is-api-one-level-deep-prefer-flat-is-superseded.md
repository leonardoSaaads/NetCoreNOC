# 79. The package is `api/`, one level deep — "prefer flat" is superseded for this subtree only

Release: v0.7.2

- **Decision**: an explicit supersession, for this subtree and no other. (v0.7.2)
- **Reason**: the subtree earned it — fourteen cohesive modules, none over 400 lines. Naming it
  `http` would shadow a stdlib package, and every existing import already says `api`. Superseding a
  standing preference quietly is how a project's rules stop meaning anything.

# 106. An empty method set is refused, not defaulted and not skipped

Release: v0.8.0

- **Decision**: refuse. (v0.8.0)
- **Reason**: defaulting to all verbs is superficially more precise and worse — it invents a
  declaration requirement for seven verbs nobody wrote, so the natural fix is to declare all seven,
  turning a mistake into seven authorizations. It also encodes an assumption about the framework's
  dispatch, the unpinned-internal dependency #101 recorded as the mechanism by which this gate
  regressed once. Refusing assumes nothing.

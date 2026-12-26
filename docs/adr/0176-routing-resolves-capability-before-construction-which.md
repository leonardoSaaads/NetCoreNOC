# 176. Routing resolves capability before construction, which is F53's structural repair

Release: v0.13.0

- **Decision**: the router returns a **decision**, and only a `view` decision is ever turned into a
  mounted component — rejecting both a check at the top of each of the 17 view loaders and a single
  check in the router before dispatch. (v0.13.0)
- **Reason**: a check is 17 chances to forget, or one thing a later refactor can reorder; a decision
  makes the refusal a *different component*, so the real one is never constructed, its
  `componentDidMount` never runs, and there is no request to suppress. **The zero is a decision, not
  a dereference.** There is exactly one call site that mounts a decision (`shell.js`); a second
  would be a second authorisation surface, which is the shape of F53.
- **Restored in v0.15.1** (#215): v0.15.0 deleted this entry on a measurement of what the tree
  cites, and the instrument could not see the one citation — an f-string in
  `tests/test_security_ui.py`. Deleting it was therefore outside #201's own rule.

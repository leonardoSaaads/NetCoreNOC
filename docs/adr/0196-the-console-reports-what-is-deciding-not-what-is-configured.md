# 196. The console reports what is DECIDING, not what is configured

Release: v0.14.0

- **What it meant for an operator**: a promoted champion, and five weights on screen that decide
  nothing, under a heading asserting that they do. It predates the tree kinds and survived two
  releases, one of them a console rewrite, because nothing had ever been promoted.
- **Decision**: split the one function into two, because it had two meanings — what the form edits,
  and what the engine is scoring with. The console leads with **"What is deciding"** and marks the
  configured weights inactive when they are. (v0.14.0, F60)
- **Reason**: the weights are still shown deliberately — an admin may retune and roll back — so the
  defect was not showing them, it was calling them active. `kind` is derived from the running scorer
  and never from the artefact row: reporting the intent of a load that failed is how a fail-safe
  becomes a second lie.

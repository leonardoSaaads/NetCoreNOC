# 175. The UI becomes an ES module graph, and the static allowlist enumerates every module

Release: v0.13.0

- **Decision**: keep the compile-time allowlist; add a test that the set on disk and the set in the
  allowlist are **equal in both directions**. (v0.13.0)
- **Reason**: serving a directory is a path-traversal surface and makes *"what does this appliance
  serve?"* unanswerable from the code — deleting a deny-by-default property to save typing.

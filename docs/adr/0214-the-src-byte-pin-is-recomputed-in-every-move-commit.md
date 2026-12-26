# 214. The `src/` byte-pin is recomputed in every move commit, and is renamed to stop naming v0.14.0

Release: v0.15.1

- **Decision**: `SRC_TREE_AT_V0_14_0` becomes `SRC_TREE_DIGEST` and is recomputed in each of the 12
  move commits rather than once at the end. The digest hashes each path alongside its contents, so a
  move already moves it. (v0.15.1)
- **Reason**: recomputing once at the end would leave the strongest whole-tree guard checking a tree
  that no longer exists for 11 commits — the `TRAP_PATH_HASHES` failure mode the brief names, at the
  scale of the whole package. The rename is because the constant would otherwise assert a claim
  about v0.14.0 that v0.15.1 has stopped making.

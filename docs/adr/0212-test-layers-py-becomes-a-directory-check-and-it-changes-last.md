# 212. `test_layers.py` becomes a directory check, and it changes last

Release: v0.15.1

- **Decision**: the 62-entry `LAYER_OF` dictionary is replaced by a five-entry directory table, and
  the replacement lands **after** every module has moved, in its own commit. No compatibility shim:
  `LAYER_OF` is kept correct through every move commit and deleted in one. (v0.15.1)
- **Reason**: changing a guard in the same commit as the thing it guards is the shape that hides a
  mistake, and a shim would be a third state that nothing measures. Keeping the old dictionary
  honest through 12 move commits costs one edited line per commit and means the layer rule is
  enforced by a guard that predates the tree at every point in the release.

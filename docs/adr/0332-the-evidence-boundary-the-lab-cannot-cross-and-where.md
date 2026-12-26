# 332. The evidence boundary the lab cannot cross, and where it is enforced

Release: v0.17.0

- **Decision** (decision 12): three guards, each demonstrated red. (a) `scenario.load` refuses ground
  truth, so generated traffic has no label to leak. (b) `tests/test_testbed.py` asserts over the AST
  that no module under `src/netcorenoc/` imports the lab. (c) `MANIFEST.in` prunes `testbed/` and
  `.dockerignore` excludes it, so it cannot ship.
- **Reason**: `PREREGISTRATION-0.10.0.md` §6 forbids the generator's truth from reaching the promotion
  path, and before this release that held because pointing a generator at a live appliance was awkward.
  v0.17.0 makes it one command, so the boundary has to move from circumstance into the tree.
- **Why the layer guard could not do (b)**: `test_layers.py::_imports` collects only `netcorenoc.*`
  names, so `from ne import control` inside `src/` would be **invisible** to it — the layer table has
  no row for a directory outside the package, and adding one would mean classifying the lab as a
  layer, which it is not. Hence a guard of its own, over the AST rather than over text.
- **Trade-off accepted**: (b) is a second import guard rather than an extension of the first. Two
  guards with clear scopes beat one guard whose scope has to be explained.
- **Measured**: injections — `from ne import control` added to `src/netcorenoc/main.py` → red, naming
  the file and line; the lab compose pointed at `netcorenoc-data` → red; pointed at `8080:8080` → red;
  `eval/corpus/fiber_cut.json` loaded as a testbed scenario → red. Control green after each.

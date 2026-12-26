# 207. Layer at the top, domains inside `engine/`

Release: v0.15.1

- **Decision**: the top level of the package is the **layer**; the 46-module `engine` layer is
  divided into six **domains** inside it. Rejected: layer-only, which moves the bucket into a folder
  and renames the problem; domain-only, which abandons the one structural rule this project has
  enforced since v0.7.3 and has a test for. (v0.15.1)
- **Reason**: the rule survives *and* the bucket is broken, and the guard gets stronger rather than
  weaker — `test_layers.py` stops being a 62-name dictionary somebody has to remember to edit and
  becomes an observation about where a file was saved (#212). The cost accepted is depth: a module
  path is now two components (`engine/model/attribution.py`) where it was one.
- **Measured**: 46 of 62 mapped modules were `engine` — a layer holding 74 % of the tree describes
  none of it. After the split the largest domain is nine modules.

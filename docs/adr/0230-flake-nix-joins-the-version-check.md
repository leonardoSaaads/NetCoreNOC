# 230. `flake.nix` joins the version check

Release: v0.15.2

- **Decision**: `tools/release_check.py` reads a fourth file, and `tests/test_structure.py` asserts
  that every place in the tree declaring a project version is one the check reads.
- **Reason**: the check exists so a release cannot be tagged with a mismatched version, and it was
  blind to a quarter of the declarations for fifteen releases. Adding the file without the test
  would leave the next declaration equally invisible; the test is the instrument, and it precedes
  the fifth file rather than following it.
- **Measured**: F73 — `flake.nix` said `0.1.0` while the check printed *"all sources agree on
  version 0.15.1"*.

# 232. `drive_http.py` and `measure.py` are removed, not completed

Release: v0.15.2

- **Decision**: delete `eval/simulation/drive_http.py` (295 lines) and `eval/simulation/measure.py`
  (278). The rest of `eval/simulation/` stays — `generator`, `shapes`, `labelling`, `diagnose`,
  `drive` and `appliance` are all reachable, and `appliance` is what `tests/test_operation.py`
  boots.
- **Reason**: **removal was chosen over completion, and the reason is that completing them is not
  worth it.** `drive_http.py` is the end-to-end HTTP drive this release rebuilt as
  `tests/test_operation.py`; keeping both leaves two implementations of one idea, one of which
  nobody runs and which takes half an hour when they do. `measure.py` reported the generated
  network's near-threshold pair distribution once, for a v0.14.0 gate document that v0.15.0
  deleted; nothing consumes its output and no release is going to.
- **Measured**: both are imported by **nothing** in the tree — not by `tests/`, not by `tools/`, not
  by the other seven simulation modules. `eval/simulation/` goes from 9 modules and 2 254 lines to
  7 and 1 681. `make eval` is byte-identical at `c2e8a0ce…`: neither file is on its path.

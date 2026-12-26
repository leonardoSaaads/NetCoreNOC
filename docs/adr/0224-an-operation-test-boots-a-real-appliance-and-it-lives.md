# 224. An operation test boots a real appliance, and it lives in `tests/`

Release: v0.15.2

- **Decision**: `tests/test_operation.py` drives a real `python -m netcorenoc.main` process — real
  SNMPv2c PDUs over a real UDP socket, arriving over time; situations asserted against the
  generator's ground truth; the console read over HTTP as a signed-in principal. It reuses
  `eval/simulation/`'s appliance host and network generator rather than reimplementing them, and
  `eval/simulation/` keeps them. Determinism is asserted on a **clock-free canonical projection**
  of the outcome, never on wall-clock output.
- **Reason**: `eval/simulation/drive_http.py` is already this test and nothing runs it; its
  ten-increment loop is half an hour of wall clock, which is why. The repair is a bounded drive in
  the suite, not a smaller reimplementation of a harness that works. `eval/` holds the frozen corpus
  and the deterministic offline harness; a live drive of the appliance is a test, so it goes where
  tests go.
- **Measured**: `eval/simulation/` is 9 modules and 2 254 lines; `tests/test_simulation.py` is 308
  lines and boots no appliance. `drive_http.py` (295 lines) and `measure.py` (278) are imported by
  nothing in the tree.

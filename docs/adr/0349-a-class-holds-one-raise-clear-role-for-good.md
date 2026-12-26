# 349. A class holds one raise/clear role for good

Release: v0.18.0 · F134

- **The defect**: `ClearPairLearner.register` guarded only the orientation it was writing — *is
  this class already a raise? is that one already a clear?* — so an alternation beginning with the
  **clear** class registered the inverse of the shipped `linkDown → linkUp` seed. `_process`
  consults `clear_to_raise` before anything else, so every subsequent `linkDown` was dispatched to
  `_handle_clear` and no alarm was raised for that link again. Measured live: eight traps ending
  `linkDown`, **0 active alarms**.
- **The decision**: a class that already holds either role may not be given the other, ever. A pair
  is a statement about which of two classes turns an alarm ON and the appliance cannot hold both
  answers; registering the inverse does not add information, it **deletes an alarm**.
- **Why not resolve the contradiction instead**: on load, a stored pair present in both directions
  is **dropped**, not adjudicated. Picking a winner means guessing which of two contradictory rows
  was right, and guessing wrong reinstates the defect silently. Dropped means the two classes are
  ordinary alarms again — the raise is visible — until `CLEAR_PAIR_SEEDS` or two clean alternations
  re-establish the pair. An integrity warning says so.
- **The control**: `test_an_unrelated_pair_is_still_learned_after_one_is_known`. A guard that
  refused to learn anything would satisfy the fix and destroy the feature.

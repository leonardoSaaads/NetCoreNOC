# 431. A repeated raise is a new occurrence when its situation is gone or it went silent

Release: v0.28.0

- **Context**: one `alarm` row is one fingerprint, shared by every occurrence, and a raise of an
  *active* alarm was always a repeat: `count + 1` and nothing else (`_process` returned before
  correlation). Driven through the real engine (`tests/test_occurrences.py`): an alarm whose
  situation an operator **closed** kept reporting into the resolved situation — active, and in no
  live view; and an OTM2 service mismatch whose **clear was lost** and that came back three hours
  later stayed in the old situation, untouched, with no new one opened.
- **Decision** (`engine/operate/occurrence.py::rearm`, one call in `_process`): a repeat is a **new
  occurrence**, correlated as an activation, when (1) no live situation holds the alarm, or (2) it
  was silent longer than `NETCORENOC_REARM_S` (3600 s, the idle window; 0 disables) **and** it is
  the only member of its situation still active. In (2) the old situation resolves as `idle` with an
  `idle_close` event naming the alarm (no training row; the console explains it). A situation with
  another active member is a live incident and keeps the repeat: concluding it would repeat
  #274's defect for the other member. A flap-suppressed fingerprint is never re-armed.
- **Not done**: a new resolution value (`0014`'s `CHECK` would need a rebuild of `situation`);
  `idle` is widened instead, from "empty bag" to "nothing arrived for the window".

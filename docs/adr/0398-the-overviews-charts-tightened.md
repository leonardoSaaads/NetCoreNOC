# 398. The Overview's charts, tightened

Release: v0.24.0

- **The critical count reads 0, never `—`, once a census has arrived.** `—` was meant as "not
  graded", but beside "of 98 active alarms" it read as broken. Ungraded alarms are counted on their
  own row, *unplaced*, directly below.
- **The active-alarm chart has headroom**: its top is a round number at least 12 % above the peak
  (100 reads on 0–120), with four dashed gridlines labelled on the left, each band a translucent fill
  under a solid edge, and a vertical cursor on the bucket under the pointer — the conventions of a
  Grafana stacked time series, so the top of the stack is never the frame.
- The estate graph is bounded (240–340 px) and sits in the narrower column; the "keeping up" card
  prints its verdict line only when there is a problem.

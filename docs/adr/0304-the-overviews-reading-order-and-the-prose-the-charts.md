# 304. The Overview's reading order, and the prose the charts replaced

Release: v0.16.6

- **Decision** (decision 1): five bands, top to bottom, answering five questions in the order an
  operator asks them: **(1) what is happening** — situations and alarms over time; **(2) where** —
  the estate map; **(3) which element is worst** — elements by active alarms; **(4) is the
  appliance itself keeping up** — CPU, memory, storage and queue depth as series; **(5) what has it
  learned** — the two learned counters. The open-situations list closes the live band and the two
  on-demand tiles stay beneath it.
- **What left**: the Overview's own `Health` component — seven tiles, two headings and two
  paragraphs — and the paragraph pointing at five offline reports. The receiver's five counters
  **did not leave**; they became one secondary line, which is the shape #300 already chose for the
  health panel's correlation counters.
- **Reason**: *"open the web application and immediately understand what is happening."* A count of
  active alarms cannot say whether it is a burst or a trickle, and that is the first thing an
  operator needs. A column series says it without being read.
- **Why the host charts appear here as well as in the top bar**: the control's sparkline is 104 x 22
  px and carries no axis. The same three metrics at full width carry one, and the top bar keeps the
  glance. One vocabulary, two sizes — never two implementations (`app/charts.js`).
- **Measured** in Chromium against a live appliance holding 1 976 replayed traps, as admin, before:
  **11 paragraphs, 172 words, 11 stat tiles, 0 charts**, and the screen **1 521 px tall at 390 px —
  1.80 viewports of scrolling** (1 215 px at 820, 1 073 px at 1440).

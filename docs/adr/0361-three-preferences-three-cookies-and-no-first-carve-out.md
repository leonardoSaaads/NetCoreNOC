# 361. Three preferences, three cookies, and no first carve-out

Release: v0.20.0

- **What happened**: the Overview's time range was written against `localStorage` and
  `tests/test_security_ui.py` refused it, exactly as ADR #172 says an absolute should behave.
- **Why the guard is right**: the value of *"no `localStorage` anywhere"* is that it is an
  absolute. The first carve-out turns it into a judgement call on every future diff, and this one
  would have been made four years after the rule was written, by an author who had not read it.
- **What ships**: `ncn_range`, beside `ncn_theme` and `ncn_nav`, with the same threat model — a
  value outside the closed set is discarded, so a hostile cookie can at worst select a supported
  range. The **closed set is passed in** rather than restated in `theme.js`, because
  `views/parts/pulse.js` owns the list of durations and its own header says that two lists of
  durations is how they come to differ by one entry.

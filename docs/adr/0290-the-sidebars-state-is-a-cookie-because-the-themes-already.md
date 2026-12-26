# 290. The sidebar's state is a cookie, because the theme's already is

Release: v0.16.4

- **Decision** (decision 3): `ncn_nav`, `SameSite=Strict`, `Path=/`, one year, holding a value from
  the closed set `{"expanded", "collapsed"}` and validated on read. Below 1100 px the sidebar is a
  horizontal strip and the preference is not read at all.
- **Reason**: `tests/test_security_ui.py` asserts `"localStorage" not in app_js`, and v0.15.3
  settled the identical question for the theme (ADR #172). Inventing a second persistence mechanism
  for a second preference is how a console comes to have two answers to *"where do preferences
  live"*. The threat model is the theme's, unchanged: a hostile cookie can at worst select a
  supported sidebar state.
- **Why not a per-user row**: a schema question, a migration and a round trip, for a preference
  that is per-**device** rather than per-account — the same operator wants it collapsed on their
  phone and expanded on the wall. Directive 10 prefers zero migrations and this one would be wrong
  even if it were free.
- **Measured**: at 390 px the shell spends **360 px of an 844 px viewport** before the work area
  starts — a 48 px nav strip, a 126 px top bar wrapped onto four rows, and 187 px of banners. 43 %
  of the phone, on the screen an operator opens first.

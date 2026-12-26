# 243. A 1.2 type scale from a 13 px body, and a 4 px spacing grid

Release: v0.15.3

- **Decision**: five type steps at 11/13/16/19/23 px plus a shared 13 px body, and spacing at
  4/8/12/16/24/32. 13 px stays the body size; what changed is the relationships between the sizes,
  not the density.
- **Reason**: the previous five were each chosen for one thing and their ratios were 1.09, 1.08,
  1.23 and 1.31 — a caption one pixel from the body it labels, and a heading three ratios away from
  the text under it. Spacing had the same problem in the other direction: 4, 8, 12, **18, 28** put
  two of five steps off the 4 px grid, so components at two removes never lined up. Zabbix density
  is about how much fits on a screen, not about how arbitrary the steps are.
- **Measured**: new ratios 11/13 = 0.85, 13/16 = 1.23, 16/19 = 1.19, 19/23 = 1.21 — one scale
  rather than four accidents. `style.css` goes from 41 custom properties to 43 (the brief's figure
  of 30 was not reproducible). `--tap: 28px` is new and is the pointer floor F81 measured against:
  the theme button was 29x23 and the situation permalink 18x17. **Not** the 44 px mobile figure —
  this is a dense operations console and 44 px rows would halve what fits on a screen.

# 231. What counts as broken presentation, and what waits for v0.15.3

Release: v0.15.2

- **Decision**: this release changes a rendered thing only when the current rendering **loses
  information or states something false**. It fixed: a link row that clipped the pair it was about,
  a caption promising two encodings the timeline does not have, a citation on screen to a document
  deleted three releases ago, a node radius that grew past the layout's own collision radius, a
  force graph with no centring force, and a spinner with no animation. It chose nothing about type,
  spacing, colour or iconography.
- **Reason**: #223 gives the identity to v0.15.3, and the hard cases needed a rule rather than a
  feeling. *"Would an operator be misled, or unable to reach a fact?"* separates a clipped label
  from a font size, and it is the same question the rest of this project asks about a number with
  no window or a bar with no figure beside it.
- **Measured**: the graph's four nodes went from **1 of 4** on canvas to **4 of 4**, and its largest
  circle from 3.79 % of the panel to 0.34 % (F77). Nothing in the palette or the type scale moved.

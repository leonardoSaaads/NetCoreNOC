# 411. Site adaptation is a paired comparison; its floors replace `operators ≥ 3`

Release: v0.26.0

- **Decision**: a site model is judged against the shipped model on **this site's newest labelled
  incidents** (held out by time, 30 %), paired per incident on log loss, with a 95 % bootstrap
  interval over incidents; plus a **do-no-harm** check on 2 000 generated benchmark pairs packaged
  in the manifest (the site model may not be worse there by more than 0.02 nats). `BETTER` needs
  the whole interval below zero. Floors: 20 labelled incidents, 6 in the held-out newest part, 4
  splits asserting a negative, labels from 3 distinct days.
- **Why these numbers**: a paired comparison's power comes from the per-incident differences, not
  from how many people made the labels. With *n* held-out incidents the 95 % interval's half-width
  is about t₀.₉₇₅,ₙ₋₁ / √n standard deviations of the per-incident difference: at *n* = 6 that is
  2.571 / 2.449 ≈ 1.05 SD, so six is the least that can declare anything — a difference smaller
  than one SD returns `INSUFFICIENT_EVIDENCE`, never a false `BETTER`. Detecting a one-SD
  improvement with 80 % power needs about ten ((1.96 + 0.84)² ≈ 7.8, plus the t correction), which
  a site reaches as labels accumulate; 20 incidents overall keep the training part at 14 or more.
  Four negative-asserting splits keep both classes present. `operators ≥ 3` measured independence
  of opinion, which the temporal-spread floor measures more directly on a one-team appliance:
  labels from three days cannot be one bad shift.
- **What did not change**: an admin switches; nothing activates itself.

# 267. The tab does not follow the card; the card stays while it is open

Release: v0.16.1

- **Decision**: a card the operator has gestured on remains in the list they are looking at until
  they collapse it, even after the gesture moves it out of that tab. The **tab does not change**,
  the badge still says `open`, and the pin lives in the screen's own state for the length of the
  visit — nowhere else, and never on the server.
- **Reason**: DECISIONS #254 makes the first gesture promote `new` → `open`, which is right and
  means the card leaves the default tab an untriaged appliance is full of. Measured in v0.16.0's
  live pass and recorded in that release's brief §5: *"the card an operator is working on
  disappears from the default tab"*. Moving the **tab** instead would be the same surprise wearing
  the other hat — the tab is what the operator chose.
- **Trade-off accepted**: for as long as the card is open, the list shows one row the tab's own
  predicate excludes. It is visibly `open`, it is the row the operator is reading, and collapsing
  releases both the pin and the held payload together — so the two notions of "I am working on
  this" have one lifetime rather than two.
- **Why not "let the card linger for N seconds"**: a timer is a second, invisible piece of state
  whose expiry an operator cannot predict, and the card would then vanish mid-sentence. Collapse
  is a thing they do.
- **Amended by its own live pass, before it shipped**: choosing a tab releases every pin too. The
  first implementation kept them, and Chromium showed a card pinned in "New" still on screen after
  a switch to "Open" — present in both lists at once. Picking a tab is the operator asking for a
  different list, which is not the act the pin is a courtesy about. A courtesy that outlives its
  reason is the second, private notion of state this entry refused to build.

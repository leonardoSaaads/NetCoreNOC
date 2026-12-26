# 297. The Situations screen re-reads its route, using the comparison that already exists

Release: v0.16.4

- **Decision** (F108): `Situations.componentDidUpdate` compares `JSON.stringify(props.params)` with
  the previous render's and, when it changed, pins and opens the newly named situation — the same
  route-key comparison `widgets.Loader` has used since v0.13.0, not a second one.
- **Reason**: a hash change inside one view is a same-document navigation, so the component is not
  remounted and the deep link was read once and never again. Measured: the address bar reads
  `#/situations/41` while the card for 38 is the one still open, silently.
- **Why the existing comparison rather than a new field**: `Loader.routeKey` is the registered
  answer to *"did the route's parameters change"* and it is one line away. Writing a second one is
  how two screens come to disagree about what a route change is.
- **Trade-off accepted**: the pin set grows by one entry per permalink followed in a visit, which is
  what #267 already specifies — a card an operator asked for stays where they are looking until they
  collapse it or pick a tab.

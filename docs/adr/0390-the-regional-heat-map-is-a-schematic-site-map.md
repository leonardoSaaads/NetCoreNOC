# 390. The regional heat map is a schematic site map, and it is its own release

Release: v0.22.0

- **Item 11's second idea**: a map of the region actually affected. Three versions were weighed.
- **A geographic map is rejected for this appliance**: it needs map tiles from an external provider,
  a licence, and egress from a NOC that may be isolated — and the console's CSP forbids external
  fetches. Loosening the CSP for tiles is a security decision this product will not make for a
  picture.
- **A schematic site map is the right version**: the operator places elements on a blank canvas or
  on an image they upload (a floor plan, a network diagram), and the heat is drawn over it. No
  provider, no licence, no egress.
- **It is not in this release**: it needs a location on the asset (a schema and a UI for entering
  it) and an upload path for the image, which is a plan of its own. Nothing here fakes it — no
  invented coordinates. The deterministic graph (#383) is the estate view this release ships.

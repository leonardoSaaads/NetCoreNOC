# 339. The vendor table is refused for this release, with the reason

Release: v0.17.1

- **Decision** (decisions 3 and 7): **no vendor rows ship.** V.3 is refused, not deferred quietly.
  `known_oids.py` gains no OID table and no data file.
- **Reason**: IV.2 requires a URL or document identifier **a reader can check**, and Part VIII
  resolves an unverifiable row to leaving it out. Every vendor row would have rested on an OID I
  could not verify against any reachable source, dressed in a citation I could not open. A table of
  plausible-looking OIDs with real-looking references is worse than no table: it is the exact failure
  — *a severity asserted on a vendor's behalf* — that prime directive 1 forbids, wearing the costume
  of the fix.
- **Trade-off accepted**: the maintainer's example (*Huawei publishes trap X as GRAVE / Remote Fail*)
  is **not** delivered. What is delivered instead covers the case that example is drawn from, by a
  different route: Huawei's own traps in the shipped corpus carry `critical`/`major`/`minor` as
  values, and those are now read. The vendor table would add the case where a vendor publishes a
  severity the trap does **not** carry — which is the part that genuinely needs the citation.
- **What a later release needs**: reachable `www.iana.org` and `www.rfc-editor.org`, or the registry
  text supplied into the repository by the maintainer. Then the rows are mechanical.
- **Measured**: both hosts 403 at the egress proxy, recorded in the proxy's own failure log.

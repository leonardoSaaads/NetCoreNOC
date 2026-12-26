# 400. A built-in trap pack: the vendors' names, and a default severity

Release: v0.24.0

- **Plug and play.** An operator should not have to type `hwEntityStandbyStatus` for
  `1.3.6.1.4.1.2011.5.25.31.1.1.1.1.3`. The appliance ships the names from the vendors' own MIB
  modules: 15 117 notifications of 28 network vendors (Huawei, Cisco and Cisco ONS, Juniper, Nokia
  SR OS and 1830 PSS, ZTE, H3C, Ciena, ADVA, Arista, Fortinet, Palo Alto, Extreme, Ericsson,
  Datacom, Raisecom, Ruijie, Coriant, Alcatel-Lucent, HPE, MikroTik…) and the standard IETF modules,
  and 115 771 objects those modules declare — the varbinds their traps carry.
- **Built by a tool, from sources a reader can open**: `tools/trappack_build.py` parses the MIB
  text (SMIv1 and SMIv2), resolves every notification to its numeric OID (RFC 3584 for v1 traps)
  and writes two deterministic gzipped TSVs into `ingest/`. This release was built from the vendors'
  own modules as collected in https://github.com/librenms/librenms `mibs/` at commit
  `a28d084223d30d10f8ac65715753eecf34792803`; the vendors' web sites are unreachable from the build
  environment. Each row names the module it came from.
- **What changed since #339.** #339 refused vendor rows because no row could be checked against a
  reachable source, and because a severity asserted on a vendor's behalf is the failure prime
  directive 1 forbids. Both conditions are now met differently: every OID and name is checkable
  against a module at a pinned commit, and **no severity is attributed to a vendor** — the grade is
  this project's published default, shown as `built-in`. #339's other guarantee holds unchanged:
  no MIB file enters the repository (`tests/test_supply_chain.py`); the pack carries derived rows
  (OID, name, module name), not MIB text.
- **The severity is a default, and says so.** A MIB almost never states a severity, so each
  notification name is graded by a published category table (`ingest/trappack.CATEGORIES`): power,
  board and signal failures critical; links, sessions, fans, temperature, optics major; utilisation
  thresholds minor; configuration, login, topology warnings; recoveries `cleared`. A name no category
  matches is left ungraded (3 969 of them) rather than guessed.
- **The lowest rung.** An operator's declaration and any declared or imported rule, at any depth,
  beat the pack; the severity a trap carried and a learned severity field beat its default. Source
  `builtin` everywhere a provenance is shown; it is not a row, so it cannot be listed or withdrawn,
  only outranked.
- **Free at ingest.** Nothing on the trap path changes. The notifications load once at startup
  (~0.4 s, ~10 MB) into a dict the catalogue reads with one lookup per class, memoised; the objects
  load only when a varbind name is first asked for. `make eval` is byte-identical.

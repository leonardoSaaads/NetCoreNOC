# 337. The standard read is value-driven, because the OID registries are unreachable

Release: v0.17.1

- **Decision** (decision 2): a severity is read from the trap's **own varbind values** when a value
  is a member of the X.733 perceived-severity vocabulary the repository already ships, with
  provenance `standard`. **No bundled OID table is used to find the field**, and none is shipped.
- **Reason**: the intended design was to key on the registered column — RFC 3877's ALARM-MIB and the
  IANA-ITU-ALARM-TC probable-cause registry. **Both sources are unreachable from this build
  environment**: `www.iana.org` and `www.rfc-editor.org` both answer **403** to the egress proxy, the
  same organisation policy denial that blocked the container registry in v0.17.0. Shipping OIDs
  recalled from memory and presenting them as registry-verified is exactly the fabrication this
  release exists to forbid (Part VIII: *if you cannot cite it, it is not placed*).
- **What the value-driven read rests on instead, and why it is stronger**: it makes **no assertion
  about any vendor**. The device transmitted the word `critical`; X.733 is the standard that defines
  that word as a perceived severity; the appliance believes the device. That is reading what the trap
  says, not asserting what a product does — and it works at whatever OID a vendor chose, which is the
  common real-world case an OID table would miss.
- **Trade-off accepted**: a varbind whose value happens to be a severity word for another reason —
  a `minor` that means a version qualifier — is read as a severity. The cost is bounded: the
  provenance says `standard`, the screen shows it, and `declared` outranks it, so an operator can
  overrule it in one gesture. The alternative is the status quo, which places nothing at all.
- **Measured**: 9 307 corpus varbind instances scanned; **2 338 carry an X.733 token as their value**,
  across four vendor arcs (Huawei `2011.6.128.1.1.2.44`, Axis `368.1.1.9`, Cisco `9.9.276.1.1.4`).
  The lab's traps carry 12. Both registry hosts: `connect_rejected … 403` at the proxy.

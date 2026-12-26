# 292. F105: the vendor column is deleted, because deriving one is a different question

Release: v0.16.4

- **Decision** (decision 5): `device.vendor` and `ne.vendor` stop being read. The graph's
  busiest-elements table loses its **vendor** column, the entity card loses `ne.vendor`, and the
  three reads that select the column stop selecting it. `device_vendor` — served on every alarm row
  and rendered by nothing — goes with them.
- **Reason**: the tooltip was the tell. *"Inferred from the enterprise arc of the OID"* describes
  `alarm_class`, a different table; it was copied from the screen where it is true. An operator
  reads an empty vendor as *"the appliance could not identify this device"* when the truth is
  *"nothing ever tried"* — the exact failure `format.js`'s own header forbids for severity.
- **Measured, after replaying all ten corpus scenarios**: `device (25, 0)` and `ne (25, 0)` — 25
  rows each, **zero** vendors, after **2 252** alarms. **Control**: the same replay's 48 alarm
  classes resolve a vendor from their enterprise arc for **46**. So the appliance can derive a
  vendor *for a trap*; it has never had one *for a device*.
- **Why not derive it**: an NE's vendor from the enterprise arcs of the traps it sends is a
  correlation question — which arc wins when an NE emits three vendors' traps, and what a wrong
  answer costs a grouping. That is not shell work, and inventing it here would be a feature hidden
  in a layout release. **ROADMAP**, with the measurement above as its starting point.
- **No migration.** The columns stay in the schema unread. Dropping them is an `ALTER` on the two
  busiest tables to remove two always-NULL columns, and directive 10 prefers zero — the cost of the
  defect is what an operator *reads*, and nothing reads them now.

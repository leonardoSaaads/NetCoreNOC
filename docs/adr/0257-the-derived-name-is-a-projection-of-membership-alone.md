# 257. The derived name is a projection of MEMBERSHIP alone, refreshed where membership changes

Release: v0.15.1

     (v0.16.0)

- **Decision**: `situation.derived_name` is stored, and it is written by the same statement group
  that changes `situation_alarm` — `create_situation`, `add_alarm_to_situation`, `merge_situations`
  and the three restructuring operations, and nowhere else. Its value is a function of the member
  count and the **distinct device addresses** of the members, and of nothing else:

  ```
  0 members                         -> "(no members)"
  1 device,  1 member               -> "10.0.0.1"
  1 device,  n > 1                  -> "Storm -> 10.0.0.1"
  2 devices, 2 members              -> "10.0.0.1 <-> 10.0.0.2"
  otherwise                         -> "Storm -> 10.0.0.1 and 3 more"
  ```
- **Reason**: *"a stored name that goes stale is worse than none"*, so staleness has to be
  structurally impossible rather than promised. Deriving on read would satisfy that too, but the
  column is required (Part V.1) and a name that survives its members being pruned is the reason —
  a resolved situation keeps its name after retention has collected the alarms it was derived from,
  and at that point it can no longer be recomputed, which is `0008`'s rule 1 exactly.
- **Why not the root alarm.** `set_root` runs on **every activation** and the root moves, so a name
  that named the root would either go stale or cost a rewrite per trap. Membership is the coarser
  input and it is the one that changes rarely.
- **Why the address and never an operator label.** A device label is free text an operator typed;
  putting it inside a server-derived name would put operator-influenced text into a field the
  console renders beside an operator's *own* name, and the two would be indistinguishable. The
  address is validated at ingest.
- **Trade-off**: one aggregate query per membership change, on the batch lock. Its cost is
  **measured in Phase 2** against the two largest corpus scenarios and against the 100 000-trap
  burst guard, and reported with the release; a name that cost the ingest path more than the
  budget allows would have to become a read-time derivation instead.
- **`operator_name` is a separate column and is never written by the server.** A model does not
  propose one in this release (Part I.2), and the guard that says so is
  `test_no_model_output_reaches_operator_name`.

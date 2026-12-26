# 260. A rename is a label, so it reuses `label.write`

Release: v0.16.0

- **Decision**: `POST /api/situations/{sid}/name` is a **fifth route** and does **not** add a fifth
  capability: it requires `label.write`, the capability that already governs naming a device and
  naming an alarm class. Supersedes nothing in #255 and #256; it extends the route count from four
  to five and leaves the capability count at 34.
- **Reason**: naming a device, naming an alarm class and naming a situation are one power — an
  operator who may put a word on a network element may put one on an incident. Part VIII's rule that
  ambiguity about whether a gesture needs its own capability resolves to *"it does"* is about
  distinct **powers**, and a fifth capability here would express a distinction nobody would ever
  configure. The three restructuring capabilities exist because a merge changes what every later
  label refers to; a name changes nothing but a heading.
- **Why not extend `POST /api/labels` with `kind: "situation"`.** That was the closer alternative
  and it was rejected on storage and on scope: `label` is keyed `(kind, target_id)` and the name
  belongs in `situation.operator_name`, beside `derived_name`, which is where the two-column
  distinction lives; and the scope decision for a situation is `situation_in_scope` — a membership
  test — rather than `scope.allows_ne`. One route with two storage backends and two scope rules is
  the overloaded route #255 refuses, one level down.
- **Trade-off**: an operator granted `label.write` for device names also gains the power to name
  situations, and a deployment cannot separate them. Accepted: the alternative is a capability whose
  only purpose is to be separable.

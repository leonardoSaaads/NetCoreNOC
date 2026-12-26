# 287. Declared text is shaped, because a name an operator chose can carry an address

Release: v0.16.3

- **Decision** (decision 8, F104): `device_label`, `class_label`, `ne_label` and `operator_name`
  join `_COMPOSITE` and take `("editor", _COARSEN)`. Each address token inside the string is
  coarsened by `coarsen_situation_name`, exactly as `derived_name` has been since v0.16.1.
- **Reason**: `FIELD_RULES` reasons that *"a label is free text a person typed, and a label passes
  through"*. That is true of the string's **origin** and false of its **content**: an editor may
  type an address a viewer's own response coarsens two fields away. It is commit `8609962`'s defect
  in the declared register, and this release puts declared text on four screens.
- **Measured**: with a device declared `core-sw at 127.0.0.10`, a **viewer** receives
  `device_ip: "127.0.0.0/24"` and `device_label: "core-sw at 127.0.0.10"` in the same body, on
  `GET /api/situations/{sid}` and `GET /api/graph`. Control: with the declaration removed, the raw
  address appears in neither. `operator_name` leaks identically on the list and the detail.
- **Why coarsened rather than dropped**: dropping loses the operator's name for every viewer to
  hide an address most names do not contain. Coarsening removes exactly what shaping hides and
  keeps what it does not, and it reuses the coarsener that already exists.
- **Trade-off accepted**: a viewer may see `core-sw at 127.0.0.0/24`, which is a name nobody typed.
  That is the same trade `derived_name` already makes, and it is the honest one.

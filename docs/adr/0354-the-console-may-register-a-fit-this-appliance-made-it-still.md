# 354. The console may register a fit this appliance made; it still may not assert a model

Release: v0.19.0

- **What changed**: `POST /api/models/register` turns a `challenger_run` the appliance itself
  fitted into a `model_version`. Until now the only way was the CLI.
- **The ground that kept it CLI-only**: *the thing that could put a new model in front of your
  traffic must not be reachable from the network.* That is honoured rather than set aside. **The
  body names a run id and nothing else** — no coefficients, no kind, no contract version — so a
  request cannot introduce a model this appliance did not fit. The parameters are read out of its
  own row. It is the construction `POST /api/promotion` already uses for its verdict, one table
  earlier, and `ModelRegisterIn` enforces it by *not having the fields* rather than by ignoring
  them.
- **What did not change**: promotion. Registering is not promoting, the judge still re-derives
  every floor, the power condition, the sealed holdout and the verdict, and an admin's click is
  the human gesture. The CLI path stays for a model fitted elsewhere, and that one is still not
  reachable from the network — which is the part of the posture doing the work.
- **Why it was worth doing**: the operator had no route from *"I have judged two hundred
  groupings"* to *"a model is deciding"* that did not require shell access to the appliance. A
  security posture that can only be satisfied by giving people a shell is not the posture anybody
  wanted.

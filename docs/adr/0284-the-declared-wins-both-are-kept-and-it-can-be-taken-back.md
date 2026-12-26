# 284. The declared wins, both are kept, and it can be taken back

Release: v0.16.3

- **Decision** (decision 5): precedence is a **read-time** decision. The learned severity is written
  and read exactly as before; a declaration is a separate row that the read prefers. Every response
  carrying a declared severity also carries the learned one, so the pill can mark which is in use
  and name the other in its `title`. A declaration is withdrawn with
  `DELETE /api/labels/{kind}/{target_id}` (`label.write`, the POST's scope rule).
- **Reason for a route rather than an empty-string POST**: `LabelIn.label` is `min_length=1`, and
  relaxing it so `""` means *delete* would make a mistyped save destroy a declaration silently. A
  declaration that cannot be undone is one nobody makes; a declaration undone by accident is worse.
- **Reason the learned value is never overwritten**: an operator and 200 observations disagreeing is
  the cheapest evidence this project can buy, and an overwrite spends it. Directive 4.
- **Trade-off accepted**: one new route and one more row in the authorization matrix, against a
  gesture the operator can reverse without an admin.

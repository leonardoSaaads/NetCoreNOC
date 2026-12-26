# 508. A person reaches brokers and NOC customers separately; one super admin reaches everything

Release: v0.31.0

- **Context**: ADR #499 limited a person by customer, which gave them that customer on both planes
  at once, and never limited an admin. The owner asked for the brokers and the NOC customers to be
  given separately — a person may watch brokers and have no NOC, or work a customer's NOC and see
  none of its brokers — for viewers, editors **and admins** alike, with at least one account that
  always reaches everything and cannot be limited, even by itself.
- **Decision (two planes)**: a person's entry in the visibility policy now holds `broker:*` or
  `broker:<id>` (the Broker plane) and `noc:*`, `noc:<id>` or `noc:none` (the NOC plane). The
  resolved scope carries the NOC's own view (`Scope.noc`: the customers given and every element
  they own); **every `/api/noc/` route is decided by it**, chosen by the perimeter from the route
  being served — one place, which no route can forget. An entry without a `noc:` selector keeps
  the old meaning (#499). `/api/me` says which planes a person has, and the console shows only
  those.
- **Decision (limited admins)**: an admin may be limited by its own entry (never a role-wide one).
  A limited admin loses every **estate-wide** capability (`rbac.ESTATE_ADMIN`): people and their
  access, the visibility and capability policies, tokens, settings, the audit log, quarantine,
  customers and brokers themselves, the vault's grants, the agents and their keys, and the
  correlation's models — so it administers its own brokers and customers and can never widen its
  own reach.
- **Decision (the super admin)**: `app_user.is_owner` — the first admin of a fresh appliance, the
  first enabled admin of an upgraded one. Never scoped (`scope_for` answers before any policy), and
  every path that would limit, demote or delete it is refused with the reason; the database holds
  that it stays an **enabled admin** as a constraint. People & access shows it with a crown and
  says why nothing on its "Brokers & customers" tab can change.
- **Not tenant isolation**: correlation still learns per broker (ADR #366); this decides what a
  person is shown and may act on.

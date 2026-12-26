# 528. Found by people using it: the rate limit is each caller's; an unsaved section is not left unnoticed

Release: v0.31.0

- **Context**: four personas driven by AI agents in real browsers, on a lab network sending live
  traps, used the console at once (an operator working a case, a customer's admin, the appliance's
  admin, a scoped viewer). Three things a person meets were wrong:
  1. the API's rate limit was a bucket **per client address**: four people opening the Overview
     together from one address — a NOC behind one NAT, VPN or the reverse proxy that terminates
     TLS — were answered *429* and saw "Could not read planned work. rate limit exceeded";
  2. in Settings → System, changing a value and opening another section dropped the change
     without a word, and closing the tab did too;
  3. a resolved case told its own owner "Read-only for you." beside a composer they could use: the
     line said *no workflow button* as if it were *no permission*.
- **Decision**:
  1. the bucket is the caller's: `principal.ref` (`user:<id>` or `token:<id>`), the address only
     when there is none. Identity is resolved before the limit (unchanged), so an unauthenticated
     flood is refused at 401 and a busy caller is still limited — wherever it comes from;
  2. General and Data retention report whether they differ from what is saved; while one does, the
     section menu holds the click and says so (`LeaveGuard`: *Stay* / *Discard and open …*) — the
     console has no `confirm()` — and `beforeunload` asks before the tab closes;
  3. the line says why nothing is offered: *Closed: nothing more to do.*, *Resolved: nothing to act
     on unless it reopens.*, *Owned by …*, *Nothing to act on now.*, and *Read-only for you.* only to
     a reader without `cases.work`.
- **Consequences**: one test proves two callers at one address have two buckets and the busy one is
  still refused (it fails with the per-address key). No route, rule or schema changed. Also checked
  in the same run and found sound: cross-broker isolation in every screen and JSON response, a
  customer admin's URL probing (`#/brokers/1..5`, Settings), a case taken, updated, sent, resolved
  and closed by the appliance's own loop — frozen, with posts refused 409.

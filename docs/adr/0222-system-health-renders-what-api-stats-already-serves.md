# 222. System health renders what `/api/stats` already serves, and the route does not change

Release: v0.15.2

- **Decision**: `queue_depth` and the five `receiver.*` counters go on the Overview. Trap rate is
  derived in the client from `receiver.received` between two polls and is labelled with the window
  it covers. `/api/stats` gains no key, so no declaration and no capability move.
- **Reason**: the appliance already measures itself and the console throws the measurements away.
  Rendering what is served is most of the value at none of the cost of a new route surface. CPU,
  memory and uptime stay absent and are recorded as absent rather than added.
- **Measured**: `/api/stats` returns 11 keys against a running appliance; the console rendered 7 of
  them and `queue_depth` plus `receiver.{received,accepted,denied,quarantined,dropped}` reached no
  screen. `receiver.denied` is the only signal an operator has that their allowlist is wrong (F68).

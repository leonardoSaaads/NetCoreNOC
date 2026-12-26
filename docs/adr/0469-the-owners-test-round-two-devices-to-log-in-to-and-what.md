# 469. The owner's test round: two devices to log in to, and what it found

Release: v0.31.0

- **Decision**: `tests/lab/noc_devices.py` — a MikroTik CRS326 (RouterOS) and a Ciena 3930 (SAOS
  10) on their own loopback addresses, each answering SSH (exec and shell), SNMP GET and sending
  the traps a fibre cut between them raises; `cut` and `repair` change what they answer. The round —
  traps, a case, an agent at Tier 1 working it over MCP with leases, an escalation to the optical
  specialist, a pending on the carrier, a repair, a resolution after checking both ends — found
  four defects, each fixed here: (1) **no command could reach a MikroTik**: RouterOS puts no read
  verb in front, so the read-only rule (`engine/noc/commands.py`) now reads a line that starts
  with `/` as RouterOS — a menu path, then `print`, `monitor … once` or (diagnostic) `ping`; no
  write word anywhere, each part of a hyphenated word counted; no bracket or brace, which RouterOS
  evaluates as a nested command; (2) **an agent's tool calls were rate-limited twice** — the MCP
  request and the route it reached in process — so a burst ran out of the bucket mid-case: a request
  the appliance makes to itself (`api/asgi_call.py`) is marked in its ASGI scope, which no client
  can set, and is not counted again; (3) a case waiting on someone showed a **climb that never
  happens** (the loop does not escalate a pending case): `escalates_at` is given only while it can;
  (4) the agent's state, hidden text in the phone's scrolling nav strip, **widened the page**.
- **Reason**: the owner asked for exactly this round — two devices like theirs, SSH open, traps
  sent — to see the NOC from an agent's side and an operator's.

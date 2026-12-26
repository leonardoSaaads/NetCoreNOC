# 462. The executor acts on a device for an agent, read only, with the host key pinned

Release: v0.31.0

- **Decision** (`engine/noc/executor.py`, `engine/noc/commands.py`, `api/routes/noc_exec.py`,
  migration `0035`): `POST /api/noc/exec` turns an agent's lease into one act on its device — a
  read-only SSH command (an exec channel, or an interactive session for CLIs that need one), an
  SNMP GET of up to twenty OIDs (v1/v2c or v3, through pysnmp), or a reachability check (ICMP through
  the system's `ping` when it may be used, else a TCP connection). The lease is checked by the one
  function introspection now uses too (`noc_gate.lease_state`). **The appliance opens the seal**; the
  answer carries the device's text, bounded to 64 KiB and marked `untrusted`, never the credential.
  **Read only, enforced twice**: a command must start with a read verb (`show`, `display`/`dis`,
  `get`; `ping` and `traceroute` need the diagnostic level), contain no `; | & > < \` $(` or control
  character, and no word that writes or escalates (`configure`, `commit`, `reload`, `clear`, `set`…).
  **The SSH host key is pinned on first use** and a different key later is refused; moving the
  credential to another host or port forgets it, and a custodian may forget it with a step-up after
  replacing a device. SSH is the optional `noc` extra (`asyncssh>=2.14.2`, past the Terrapin fix);
  the image installs it; without it SSH answers "unavailable". Every act is a `noc.exec` audit row
  (agent, credential, kind, a digest and the first characters of the command, outcome) and a lease
  use; naming a case posts the act and its answer to the case feed, `internal`.
- **Reason**: the owner chose asyncssh as an optional extra and read-only commands for agents and
  playbooks. A lease that only described a credential could not reach a device; this is where the
  secret is used without leaving the appliance, and where what a device says is fenced off from
  what a model might take as instructions.

# 463. Playbooks: troubleshooting trees agents write, run before the NOC is called

Release: v0.31.0

- **Decision** (`engine/noc/playbook.py`, `engine/noc/runbook.py`, `api/routes/playbooks.py`,
  migration `0035`): a playbook is a JSON tree — **data, never code**, validated whole when stored:
  known keys only, bounded sizes, every branch reaching a leaf, no cycle, nothing unreachable, and
  every SSH step read-only. A step does one thing (`reach`, `ssh`, `snmp_get`) or only decides, and
  branches on four fixed tests: did it work, does the answer contain a phrase (or not), is the
  number after a label above or below a value, is the element of a vendor. The only values put into
  a command, a test's phrase or a leaf's text are the element's address and the root alarm's entity,
  refused unless plain; a test naming one the situation lacks cannot decide, and the case is queued.
  Leaves end the case three ways: `resolve` (a cause, a solution, and `clear_alarms` when the tree
  verified the alarm is gone on the device), `pending` (a status, the customer update, the next
  update), or `queue`. A playbook matches on vendors, trap OID prefixes and severities. **A new case
  that a playbook matches goes to `auto` first**; the playbook loop walks it outside the lock, posts
  every step and the device's answer to the case feed, audits every device act (`noc.exec`) and the
  run (`noc.playbook.run`) under the playbook's name, and applies the leaf only while the case is
  still `auto` — a person who took it wins. A run past its `timeout_s` (30 s – 30 min), a failed
  one, one whose conclusion could not be applied, or one a restart interrupted sends the case to the
  NOC queue; its take clock starts there. A playbook is active as soon as it is stored; reading and
  writing them is `playbooks.*` (an admin's until #465 made it the agents' too). The credential a step uses is the vault's, for the element's address, with agent
  access switched on, at the least access level the command needs.
- **Reason**: the owner's design — after a case is resolved the agent writes a tree (ping, is it
  Ciena, is it SAOS 10, is the alarm still active on the device, then the port's power…) so the next
  similar case is handled without calling the NOC; and the owner's choice that playbooks are active
  at once, read only. Fixed tests on the device's text, never evaluated expressions, are what let an
  AI write a playbook without being able to write a program.

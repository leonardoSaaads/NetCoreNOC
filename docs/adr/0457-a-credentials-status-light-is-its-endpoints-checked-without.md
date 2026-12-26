# 457. A credential's status light is its endpoint's, checked without opening the seal

Release: v0.31.0

- **Decision** (`engine/noc/health.py`, `engine/noc/probe.py`): green — the last check answered
  the protocol and so did every one of the last five; yellow — one of them did not (intermittent)
  or the answer took 2 s or more; red — the last check did not answer; grey — never checked, checks
  off, or a UDP kind (SNMP) that cannot be checked without the credential. A check connects and,
  for SSH/SFTP and SMTP, reads the greeting (`SSH-`, `220`); it sends nothing and never decrypts.
  A supervised loop checks monitored credentials every `NETCORENOC_NOC_CHECK_S` (300 s; 0 off),
  sixteen at once, 5 s each, reading on a reader and taking the lock only to record; a custodian
  can "Check now". Fifty checks are kept per credential.
- **Reason**: the owner's example — a host that lost its connection shows red; intermittence
  yellow. Proving the password itself means logging in with it, which is the executor's job and
  does not exist yet, so green is stated as "the endpoint answers", beside the light, not implied.

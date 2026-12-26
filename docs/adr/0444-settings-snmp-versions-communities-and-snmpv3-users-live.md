# 444. Settings → SNMP: versions, communities and SNMPv3 users, live

Release: v0.30.0

- **Decision**: the receiver takes an immutable `SnmpPolicy` (`ingest/snmpconf.py`) it swaps by
  attribute assignment — no lock on the datagram path. Default: v1 and v2c, any community (the
  zero-configuration promise, unchanged). An admin may switch versions off, accept only listed
  communities (stored as the HMAC the receiver already computes, F4) and add SNMPv3 users: USM
  (`ingest/usm.py`) with HMAC-MD5/SHA/SHA-2, DES, 3DES and AES-128/192/256 (Blumenthal and Cisco's
  Reeder), keys localized to each sender's engine ID and cached (bounded), so one user works for
  every device unless pinned to an engine. RFC 3414 replay protection is on, with a switch.
  Passphrases are stored as RFC 3414 master keys. Every refusal is a quarantine reason.
- **Privacy needs `cryptography`**: the standard library has no cipher, and writing AES here would
  be writing crypto. It is the optional `snmpv3` extra — the core stays five dependencies, the
  Docker image and the Nix package include it, and without it an encrypted trap is quarantined as
  `v3-privacy-unavailable`, never dropped. A stored policy with problems refuses to start (F69).

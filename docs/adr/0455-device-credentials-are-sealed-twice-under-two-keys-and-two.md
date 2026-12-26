# 455. Device credentials are sealed twice, under two keys and two ciphers, and bound to where they work

Release: v0.31.0

- **Decision** (`crosscutting/secretbox.py`): a credential's fields are JSON, encrypted with a fresh
  256-bit data key under **ChaCha20-Poly1305**; the data key is wrapped with **AES-256-GCM** under a
  subkey of a second key file, the **secrets key** (`NETCORENOC_SECRETS_KEY_FILE`, default
  `<data dir>/secrets.key`, created `0600`, a world-readable file refused); the whole envelope is
  sealed again with **AES-256-GCM** under a subkey of `secret.key` (`vault.Vault.wrap`). Both
  layers authenticate the credential's **binding** — reference, kind, host, port, protocol version,
  access level (`engine/noc/kinds.py::binding`) — so a row whose host is rewritten does not open,
  and changing any of them is a re-seal under step-up. Each key's identifier is in the token
  (`ncs1:…`), so the wrong key says so. Lists never select the sealed column. Keys in one directory
  are allowed and said (principle 1): the Secrets screen tells custodians to mount the secrets key
  elsewhere. The kinds (SSH password or key, SFTP, SNMP v1/v2c and v3, API token, SMTP, other)
  and four access levels (view only, diagnostic, operator, root) are one catalogue the form and the
  validation both read.
- **Reason**: the owner asked for "a sealed box, at least two layers, very strong" for root
  credentials of backbone equipment. Two independent keys mean a stolen database plus one key file
  opens nothing; two cipher families mean one primitive's failure is not enough; the binding closes
  the attack a database writer actually has — redirecting a password to their own host. No new
  dependency: `cryptography` is already core (#453).

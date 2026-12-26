# 544. Key rotation: previous keys read only, `admin rekey` re-seals, the audit chain checkpointed

Release: v0.31.0

- **Context**: every sealed value and every password hash is bound to `secret.key`, and every
  stored device credential to `secrets.key` (ADRs #453, #455). ADR #540 left their rotation open:
  a leaked key meant protecting the database and its backups, with no way to move to a new key.
- **Decision**:
  1. **A key file holds up to four keys, one a line** (`vault.MAX_KEYS`, `parse_keys`): the first
     is the key in use — every new seal, digest and pepper — the others **previous** keys, read
     only. A sealed value names its key (`kid`) and opens under it; an address lookup matches a
     digest made under any key. As Django's `SECRET_KEY_FALLBACKS` and Laravel's
     `APP_PREVIOUS_KEYS` do. `secrets.key` works the same way, and a credential lease signed under a
     previous key verifies until that key is removed.
  2. **Passwords name their key**: the `scrypt-p2` scheme carries the key's identifier;
     `scrypt-p1` (keyed, no key named) is tried under each key; a hash not made with the key in use
     is rewritten at its owner's next sign-in (`auth.needs_rehash`).
  3. **`python -m netcorenoc admin rekey`** (`engine/operate/rekey.py`, `store/keyring.py`), run
     beside the appliance once every process restarted with the new files — it refuses before
     (`ROTATION_META`, `SECRETS_ROTATION_META`, noted at start): it checks the audit chain under
     every key held and stops on a break; re-seals, 200 rows a transaction, every value a previous
     key sealed — personal data, authenticator secrets, `meta`'s secrets, the NOC's credentials
     (both layers, under a fresh data key) — and recomputes the address digests, leaving a value
     the appliance rewrote meanwhile; appends a **checkpoint** to the audit log sealed under the
     key in use; and records the key in use as the database's. `--status` only counts.
  4. **The audit log is never rewritten** (`audit_seal.py`): it is append-only, and rewriting its
     seals is what an attacker with the key would do. The checkpoint's hash commits, through the
     chain, to every row before it, so a row before the newest checkpoint is vouched for by the
     chain once the old key is gone.
  5. **What cannot be re-sealed is reported, never guessed**: a password (only its owner's next
     sign-in can) and a recovery code (a digest of a code nobody stored). Both keep working while
     the previous key is in the file; once it is removed, the report says which accounts need
     `admin reset-password` and which a new set of codes.
  6. **On Kubernetes** ([runbook §7](../runbook.md)): the keys Secret is immutable, so a rotation
     deletes it and External Secrets writes it from the vault again; the running pods keep the
     files they started with until their rolling restart, the standby first.
- **Measured** in the lab: both files rotated with the appliance running and the agent's Gemini
  key sealed; `admin rekey` re-sealed 5 values; the audit chain verified (81 entries, then 90 with
  the old key removed); sign-in rewrote the password; the agent was interrupted by the restart,
  resumed and finished; the console worked before and after.
- **Rejected**: re-sealing at start (a start that takes minutes, and a crash halfway leaves two
  keys in use with nothing recorded); rewriting the audit seals (above); a KMS envelope for every
  value (no KMS on the organization's own servers; a later option for a managed cluster).
- **Consequences**: `crosscutting/vault.py`, `secretbox.py`, `auth.py`, `totp.py`,
  `twostep.py`, `audit.py`, `audit_sections.py`, `audit_seal.py` (new); `store/keyring.py`
  (new), `sealing.py`, `second_factor.py`, `recovery.py`, `availability_cli.py`;
  `engine/operate/rekey.py` (new); `__main__.py` (`admin rekey`); `docs/runbook.md` §7,
  `security.md`, `configure.md`. Tests: `tests/security/test_key_rotation.py`,
  `tests/ops/test_rekey.py`, `tests/security/test_auth.py`, `test_recovery.py`. No migration.

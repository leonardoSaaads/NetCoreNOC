"""An audit row's seal, and how a key rotation keeps the chain checkable (ADRs #453, #544).

Out of `audit.py` at the 400-line guard. A row's **seal** is its hash keyed with the secret key
(`entry_mac`): the hash chain shows a row was changed, the seal shows the whole chain was not
rewritten by someone without the key.

**Rotation.** The audit log is append-only (`audit_log_append_only`): a row's seal is never
rewritten under a new key. While the previous key is in the key file, a seal made with it checks
(`mac_ok`). Before that key is removed, ``admin rekey`` checks the whole chain and appends a
**checkpoint** (`REKEY_ACTION`) sealed with the key in use. Its hash commits, through the chain, to
every row before it; so a row before the newest checkpoint whose seal the key in use checks is
vouched for by the chain alone (`rekey_anchor`) — rewriting it means rewriting every hash up to
the checkpoint, whose seal then fails.
"""

from __future__ import annotations

import hmac
from collections.abc import Mapping, Sequence
from typing import Any

from netcorenoc.crosscutting.sealing import vault

__all__ = ["MAC_PLACE", "REKEY_ACTION", "entry_mac", "mac_ok", "rekey_anchor"]

#: Where an audit row's seal is placed in the vault's keyed digests.
MAC_PLACE = "audit_log.mac"
#: The checkpoint ``admin rekey`` appends once the chain checked under every key (ADR #544).
REKEY_ACTION = "vault.rekey"


def entry_mac(entry_hash: str) -> str:
    """A row's seal: its hash, keyed. Needs the process's secret key."""
    return vault.current().index(MAC_PLACE, entry_hash)


def mac_ok(mac: str, entry_hash: str) -> bool:
    """Whether ``mac`` is the row's seal under the key in use or a previous one."""
    return any(hmac.compare_digest(mac, m) for m in vault.current().indexes(MAC_PLACE, entry_hash))


def rekey_anchor(rows: Sequence[Mapping[str, Any]]) -> int:
    """The id of the newest rotation checkpoint sealed with the key in use, or 0: every row before
    it is vouched for by the hash chain up to it."""
    for row in reversed(rows):
        mac = row.get("mac") if row["action"] == REKEY_ACTION else None
        if mac is not None and hmac.compare_digest(str(mac), entry_mac(row["entry_hash"])):
            return int(row["id"])
    return 0

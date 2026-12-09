"""A broker's proxy token: made once, shown once, kept as its hash (ADRs #494, #511).

Shared by `brokers/brokers.py` (a new proxy broker gets one) and `brokers/broker_admin.py` (a new
token replaces it); route modules never import one another.
"""

from __future__ import annotations

import hashlib
import secrets

__all__ = ["TOKEN_PREFIX", "issue_token"]

#: Marks a proxy token in a configuration file or a leaked log line, as `ncn_` marks an API token.
TOKEN_PREFIX = "ncp_"  # nosec B105 - a marker in front of a random token, not a credential


def issue_token() -> tuple[str, str, str]:
    """``(token, its SHA-256, its last four characters)``. The token leaves in one response."""
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    return token, hashlib.sha256(token.encode()).hexdigest(), token[-4:]

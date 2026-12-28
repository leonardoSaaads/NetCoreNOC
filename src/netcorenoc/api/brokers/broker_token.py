"""The tokens that name a broker: made once, shown once, kept as their hash (ADRs #494, #511).

A remote proxy's, and a gNMI collector's (ADR #612). Shared by the route modules that make them and
by the two doors they open; route modules never import one another.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Iterable
from typing import TYPE_CHECKING

from fastapi import Request

from netcorenoc.store.core import rows

if TYPE_CHECKING:  # pragma: no cover - type-only, no runtime edge
    from netcorenoc.store import Store

__all__ = ["TOKEN_PREFIX", "bearer", "issue_token", "named", "speaks_for"]

#: Marks a proxy token in a configuration file or a leaked log line, as `ncn_` marks an API token.
TOKEN_PREFIX = "ncp_"  # nosec B105 - a marker in front of a random token, not a credential


def issue_token(prefix: str = TOKEN_PREFIX) -> tuple[str, str, str]:
    """``(token, its SHA-256, its last four characters)``. The token leaves in one response."""
    token = prefix + secrets.token_urlsafe(32)
    return token, hashlib.sha256(token.encode()).hexdigest(), token[-4:]


def bearer(request: Request) -> str | None:
    """The hash of the token a request carries; None when it carries none that could be one."""
    header = request.headers.get("authorization", "")
    if not header.startswith("Bearer ") or len(header) > 200:
        return None
    return hashlib.sha256(header[7:].strip().encode()).hexdigest()


def named(known: Iterable[tuple[int, str, bool]], digest: str | None) -> tuple[int, bool] | None:
    """The broker a token names, and whether it is on. Every hash is compared, whatever matched, so
    the time an answer takes says nothing about how close a guess came."""
    found: tuple[int, bool] | None = None
    for broker_id, stored, enabled in known:
        if hmac.compare_digest(stored, digest or "") and found is None:
            found = (broker_id, enabled)
    return found


async def speaks_for(store: Store, broker_id: int) -> None:
    """The token said whose it is: from here on its request touches the rows of that broker's
    customer and of no other (ADR #610)."""
    broker = await store.broker(broker_id)
    rows.limit([] if broker is None else [int(broker["organization_id"])])

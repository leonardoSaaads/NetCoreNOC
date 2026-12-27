"""Waking an agent that runs elsewhere: one signed POST (ADR #467).

The `webhook` adapter's whole act. The agent — Claude Code behind a small receiver, Codex, OpenClaw,
a service of one's own — learns why it was woken (the run, the trigger, the case) and where to
work (the MCP endpoint), and does the work there with its own key. The request carries no
credential: it is **signed**, so the agent can tell the appliance's wake-ups from anyone else's —

    X-NetCoreNOC-Signature: t=<unix seconds>,v1=<hex HMAC-SHA256 of "<t>.<body>">

with the signing key it was given once, when it was hired. A receiver should refuse a signature
older than five minutes (a replay) and compare in constant time.

In a worker thread, through the appliance's one client (`crosscutting/net/outbound.py`): with a
timeout and no redirect followed — the address is an admin's, and a redirect is not where they
pointed the appliance.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from netcorenoc.crosscutting.net import outbound

__all__ = ["HEADER", "Delivery", "deliver", "sign", "verify"]

HEADER = "X-NetCoreNOC-Signature"
#: A signature older than this is a replay.
TOLERANCE_S = 300


@dataclass(frozen=True)
class Delivery:
    ok: bool
    status: int | None
    detail: str


def sign(key: str, body: bytes, at: float) -> str:
    stamp = str(int(at))
    mac = hmac.new(key.encode(), stamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    return f"t={stamp},v1={mac}"


def verify(key: str, body: bytes, header: str, now: float) -> bool:
    """What a receiver does (and what the tests do): the signature matches and is recent."""
    try:
        parts = dict(p.split("=", 1) for p in header.split(","))
        stamp = int(parts["t"])
    except KeyError, ValueError:
        return False
    if abs(now - stamp) > TOLERANCE_S:
        return False
    return hmac.compare_digest(sign(key, body, stamp), header)


def _post(url: str, body: bytes, signature: str, timeout: float) -> Delivery:
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "NetCoreNOC-agent-wake/1",
        HEADER: signature,
    }
    try:
        answer = outbound.request(
            "POST", url, body=body, headers=headers, timeout=timeout, plain_anywhere=True
        )
    except outbound.OutboundError as exc:
        return Delivery(False, None, str(exc)[:200])
    return Delivery(answer.ok, answer.status, f"HTTP {answer.status}")


async def deliver(url: str, key: str, payload: Mapping[str, Any], timeout: float) -> Delivery:
    """POST ``payload``, signed with ``key``; never raises."""
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    signature = sign(key, body, time.time())
    return await asyncio.to_thread(_post, url, body, signature, timeout)

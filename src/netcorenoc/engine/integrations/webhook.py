"""Any other system: a signed POST for each notice, as Standard Webhooks describes it (ADR #580).

The headers, the signature and the secret are those of https://www.standardwebhooks.com, so the
receiver verifies one with a library that already exists in its language::

    webhook-id: <the same on every attempt>
    webhook-timestamp: <seconds>
    webhook-signature: v1,<base64 HMAC-SHA256 of "<id>.<timestamp>.<body>">

A receiver answers any 2xx; anything else is tried again. The address is kept as a secret: many
systems give one whose path is the only thing that protects it.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import time
from collections.abc import Mapping
from datetime import UTC, datetime
from urllib.parse import urlsplit

from netcorenoc.crosscutting.net import outbound
from netcorenoc.engine.integrations.model import (
    TEST,
    Connection,
    Field,
    IntegrationError,
    Kind,
    Notice,
    SendError,
    Sent,
)

__all__ = ["KIND", "sign"]

_PREFIX = "whsec_"


def _key(secret: str) -> bytes:
    """The signing key a ``whsec_`` secret holds: 24 to 64 bytes, or :class:`IntegrationError`."""
    try:
        key = base64.b64decode(secret.removeprefix(_PREFIX), validate=True)
    except binascii.Error as exc:
        raise IntegrationError("the signing secret is whsec_ and base64") from exc
    if not secret.startswith(_PREFIX) or not 24 <= len(key) <= 64:
        raise IntegrationError("the signing secret is whsec_ and 24 to 64 bytes in base64")
    return key


def sign(secret: str, message: str, at: int, body: bytes) -> str:
    mac = hmac.new(_key(secret), f"{message}.{at}.".encode() + body, hashlib.sha256)
    return "v1," + base64.b64encode(mac.digest()).decode("ascii")


def _body(notice: Notice) -> bytes:
    case = {
        "id": notice.case_id,
        "priority": notice.priority,
        "status": notice.status,
        "resolved": notice.over,
        "title": notice.title,
        "customer": notice.customer,
        "owner": notice.owner,
        "url": notice.url,
    }
    document = {
        "type": TEST if notice.event == TEST else f"case.{notice.event}",
        "timestamp": datetime.fromtimestamp(notice.at, UTC).isoformat().replace("+00:00", "Z"),
        "data": {
            "message": notice.line,
            "case": None if notice.event == TEST else case,
        },
    }
    return json.dumps(document, separators=(",", ":")).encode()


def send(connection: Connection, notice: Notice) -> Sent:
    body, at = _body(notice), int(time.time())
    message = f"{connection.ref}_{notice.key}".replace(":", "_")
    headers = {
        "Content-Type": "application/json",
        "webhook-id": message,
        "webhook-timestamp": str(at),
        "webhook-signature": sign(connection.secrets["secret"], message, at, body),
    }
    try:
        answer = outbound.request("POST", connection.secrets["url"], body=body, headers=headers)
    except outbound.OutboundError as exc:
        raise SendError(str(exc)) from exc
    if not answer.ok:
        raise SendError(f"the receiver answered HTTP {answer.status}", after=answer.retry_after)
    return Sent(place=urlsplit(connection.secrets["url"]).netloc[:120])


def _clean(_config: Mapping[str, str], secrets: Mapping[str, str]) -> None:
    if "url" in secrets and not outbound.well_formed(secrets["url"]):
        raise IntegrationError("the address looks like https://example.com/hooks/noc")
    if "secret" in secrets:
        _key(secrets["secret"])


KIND = Kind(
    id="webhook",
    label="Webhook",
    about="Any other system that takes an HTTP request.",
    fields=(
        Field(
            "url",
            "Address",
            secret=True,
            legible=True,
            placeholder="https://example.com/hooks/noc",
            help="It receives a JSON document and answers any 2xx.",
            max_len=1000,
        ),
        Field(
            "secret",
            "Signing secret",
            secret=True,
            help="The receiver checks each request with it (Standard Webhooks).",
            link=("How to check it", "https://www.standardwebhooks.com"),
            generated=True,
        ),
    ),
    send=send,
    events=("opened", "late", "people", "resolved"),
    min_priority="minor",
    pace_s=0.0,
    follows=False,
    clean=_clean,
)

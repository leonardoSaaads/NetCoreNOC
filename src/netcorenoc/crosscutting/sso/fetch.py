"""The requests to the identity provider: HTTPS, bounded, and to where they were sent (ADR #570).

The client is the appliance's one (`crosscutting/net/outbound.py`, ADR #581): no redirect followed,
the certificate always checked, the size bounded, so nothing between the two can move a client
secret to another host. Two things are the provider's own: ten seconds and no more, since a person
waits at the sign-in screen, and **plain HTTP only to this machine**, for a development provider on
the same host.

Blocking, like the mail senders: callers run it in a thread.
"""

from __future__ import annotations

import base64
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

from netcorenoc.crosscutting.net import outbound

__all__ = ["FetchError", "acceptable_url", "get_json", "post_form"]

TIMEOUT_S = 10.0
_LOCAL = frozenset({"localhost", "127.0.0.1", "::1"})


class FetchError(Exception):
    """The provider did not answer, or answered something unusable — in a sentence."""


def acceptable_url(url: str) -> bool:
    """An absolute HTTPS address with no credentials in it; HTTP only for this machine."""
    if not outbound.well_formed(url):
        return False
    parts = urlsplit(url)
    return parts.scheme == "https" or parts.hostname in _LOCAL


def _read(
    method: str, url: str, headers: Mapping[str, str], ca_pem: str, body: bytes | None = None
) -> tuple[int, dict[str, Any]]:
    host = urlsplit(url).netloc
    if not acceptable_url(url):
        raise FetchError(f"{host or 'the address'} is not an https address")
    try:
        answer = outbound.request(
            method, url, body=body, headers=headers, ca_pem=ca_pem, timeout=TIMEOUT_S
        )
    except outbound.OutboundError as exc:
        raise FetchError(str(exc)) from exc
    document = answer.json()
    if document is None:
        raise FetchError(f"{host} answered HTTP {answer.status} and not a JSON object")
    return answer.status, document


def get_json(url: str, *, ca_pem: str = "", bearer: str = "") -> dict[str, Any]:
    """The JSON object at ``url``; :class:`FetchError` for anything but a 200."""
    headers = {"Accept": "application/json"}
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    status, body = _read("GET", url, headers, ca_pem)
    if status != 200:
        raise FetchError(f"{urlsplit(url).netloc}{urlsplit(url).path} answered HTTP {status}")
    return body


def post_form(
    url: str, form: dict[str, str], *, ca_pem: str = "", basic: tuple[str, str] | None = None
) -> tuple[int, dict[str, Any]]:
    """POST a form; the status and the JSON object, an OAuth error (HTTP 400) included.

    ``basic`` is the client's id and secret, each form-encoded before the header is built, as
    RFC 6749 §2.3.1 has it — a secret with a ``%`` or a ``:`` in it is otherwise refused.
    """
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    if basic is not None:
        pair = ":".join(quote(part, safe="") for part in basic)
        headers["Authorization"] = "Basic " + base64.b64encode(pair.encode()).decode("ascii")
    data = urlencode(form).encode("ascii")
    return _read("POST", url, headers, ca_pem, data)

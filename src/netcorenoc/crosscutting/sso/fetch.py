"""The requests to the identity provider: HTTPS, bounded, and to where they were sent (ADR #570).

* **No redirect is followed.** Discovery, keys and tokens are read from the addresses the
  configuration and the provider's own document name; an answer that points elsewhere is refused,
  so nothing between the two can move a client secret to another host.
* **Bounded**: ten seconds and half a megabyte, whatever the other side sends.
* **Verified**: the certificate is always checked. A provider behind a company's own certificate
  authority is reached by giving that authority's certificate, never by turning the check off.
* **Plain HTTP only to this machine**, for a development provider on the same host.

Blocking, like the mail senders: callers run it in a thread.
"""

from __future__ import annotations

import base64
import http.client
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

__all__ = ["FetchError", "acceptable_url", "get_json", "post_form"]

TIMEOUT_S = 10.0
MAX_BYTES = 512 * 1024
_LOCAL = frozenset({"localhost", "127.0.0.1", "::1"})


class FetchError(Exception):
    """The provider did not answer, or answered something unusable — in a sentence."""


def acceptable_url(url: str) -> bool:
    """An absolute HTTPS address with no credentials in it; HTTP only for this machine."""
    try:
        parts = urlsplit(url)
        host, _port = parts.hostname, parts.port
    except ValueError:
        return False
    if not host or parts.username or parts.password or parts.fragment or "\\" in url:
        return False
    if not url.isprintable() or " " in url:
        return False
    return parts.scheme == "https" or (parts.scheme == "http" and host in _LOCAL)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args: Any, **_kwargs: Any) -> None:
        return None  # urllib then raises the 3xx as an HTTPError


def _opener(ca_pem: str) -> urllib.request.OpenerDirector:
    try:
        context = ssl.create_default_context()
        if ca_pem:
            context.load_verify_locations(cadata=ca_pem)
    except (ssl.SSLError, ValueError) as exc:
        raise FetchError("the certificate authority is not a certificate in PEM form") from exc
    return urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=context))


def _read(request: urllib.request.Request, ca_pem: str) -> tuple[int, dict[str, Any]]:
    host = urlsplit(request.full_url).netloc
    if not acceptable_url(request.full_url):
        raise FetchError(f"{host or 'the address'} is not an https address")
    try:
        with _opener(ca_pem).open(request, timeout=TIMEOUT_S) as answer:
            status, raw = int(answer.status), answer.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as exc:
        if 300 <= exc.code < 400:
            raise FetchError(f"{host} answered with a redirect, which is not followed") from exc
        status, raw = exc.code, exc.read(MAX_BYTES + 1)
    except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
        reason = getattr(exc, "reason", None) or exc
        if isinstance(reason, ssl.SSLCertVerificationError):
            raise FetchError(
                f"{host}'s certificate is not trusted here ({reason.verify_message}): give the "
                "certificate authority that signed it"
            ) from exc
        raise FetchError(f"{host} did not answer: {reason}") from exc
    if len(raw) > MAX_BYTES:
        raise FetchError(f"{host} answered more than {MAX_BYTES // 1024} KiB")
    try:
        body = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise FetchError(f"{host} answered HTTP {status} and no JSON") from exc
    if not isinstance(body, dict):
        raise FetchError(f"{host} answered HTTP {status} and not a JSON object")
    return status, body


def get_json(url: str, *, ca_pem: str = "", bearer: str = "") -> dict[str, Any]:
    """The JSON object at ``url``; :class:`FetchError` for anything but a 200."""
    headers = {"Accept": "application/json"}
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    status, body = _read(urllib.request.Request(url, headers=headers), ca_pem)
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
    return _read(urllib.request.Request(url, data=data, headers=headers), ca_pem)

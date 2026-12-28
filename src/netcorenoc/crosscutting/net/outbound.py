"""One request to another system: bounded, verified, and to where it was sent (ADR #581).

An address an admin typed is still an address the appliance opens from inside the network, so every
request made through here keeps the same rules:

* **No redirect is followed**: an answer that points elsewhere moves neither a token nor a message
  to a host nobody named.
* **The certificate is always checked**; a company's own authority is given, never the check
  turned off.
* **Plain HTTP stays in the house**: it reaches this machine and private addresses, nothing else.
* **Never a link-local or cloud metadata address**, where a server hands out its own credentials.
  Both rules look at the address the connection was really made to, after the name was resolved and
  before the request is sent, so a name that resolves elsewhere the second time gains nothing.
* **Outside alone, when asked** (``public_only``): a customer's plugin reaches the internet and not
  this network, where the database, the other customers' devices and their plugins are (ADR #581).
* **Bounded** in time and in size, whatever the other side sends.
* **Errors name the host, never the address**: some systems carry their token in it.

Blocking, like the mail senders: callers run it in a thread.
"""

from __future__ import annotations

import http.client
import ipaddress
import json
import socket
import ssl
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

__all__ = ["Answer", "OutboundError", "request", "well_formed", "where"]

TIMEOUT_S = 15.0
MAX_BYTES = 512 * 1024
#: Metadata services outside the link-local range: AWS over IPv6, Alibaba Cloud and Oracle Cloud.
_METADATA = frozenset(
    ipaddress.ip_address(a) for a in ("fd00:ec2::254", "100.100.100.200", "192.0.0.192")
)


class OutboundError(Exception):
    """The request could not be made, or got no usable answer — in a sentence without a secret."""


@dataclass(frozen=True)
class Answer:
    status: int
    headers: Mapping[str, str]
    body: bytes

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    def json(self) -> dict[str, Any] | None:
        """The answer as a JSON object, or None when it is not one."""
        try:
            value = json.loads(self.body)
        except ValueError:
            return None
        return value if isinstance(value, dict) else None

    @property
    def retry_after(self) -> float | None:
        """The seconds the other side asked to wait, when it said so in seconds."""
        text = (self.headers.get("retry-after") or "").strip()
        return float(text) if text.isascii() and text.isdigit() else None


def well_formed(url: str) -> bool:
    """An absolute http(s) address with a host, and no credentials or fragment in it."""
    try:
        parts = urlsplit(url)
        host, _port = parts.hostname, parts.port
    except ValueError:
        return False
    if not host or parts.username or parts.password or parts.fragment or "\\" in url:
        return False
    return parts.scheme in ("http", "https") and url.isprintable() and " " not in url


def _address(text: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    address = ipaddress.ip_address(text.split("%", 1)[0])
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped
    return address


def _refusal(peer: str, *, plain: bool, public: bool = False) -> str | None:
    """Why the address a connection was made to is not one to talk to; None when it is."""
    address = _address(peer)
    if address.is_link_local or address.is_multicast or address.is_unspecified:
        return "resolves to an address reserved for the machine it runs on"
    if address in _METADATA:
        return "resolves to a cloud metadata address"
    if plain and address.is_global:
        return "is outside this network: use https"
    if public and not address.is_global:
        return "is inside this network"
    return None


def where(host: str) -> str:
    """``inside`` this network, ``outside`` it, or ``unknown`` when the name does not resolve here.
    One address inside is enough: which of them a connection takes is not ours to choose."""
    name = urlsplit(f"//{host}").hostname or ""
    try:
        found = {str(info[4][0]) for info in socket.getaddrinfo(name, None)}
    except OSError, UnicodeError:
        return "unknown"
    return "outside" if all(_address(a).is_global for a in found) else "inside"


class _RefusedError(OSError):
    pass


def _check(connection: http.client.HTTPConnection, *, plain: bool, public: bool = False) -> None:
    why = _refusal(str(connection.sock.getpeername()[0]), plain=plain, public=public)
    if why is not None:
        connection.close()
        raise _RefusedError(why)


class _Inside(http.client.HTTPConnection):
    def connect(self) -> None:
        super().connect()
        _check(self, plain=True)


class _Anywhere(http.client.HTTPConnection):
    def connect(self) -> None:
        super().connect()
        _check(self, plain=False)


class _Verified(http.client.HTTPSConnection):
    def connect(self) -> None:
        super().connect()
        _check(self, plain=False)


class _Outside(http.client.HTTPSConnection):
    def connect(self) -> None:
        super().connect()
        # Through a proxy the peer is the proxy, and `request` looked at the name before.
        _check(self, plain=False, public=getattr(self, "_tunnel_host", None) is None)


class _Plain(urllib.request.HTTPHandler):
    def __init__(self, connection: type[http.client.HTTPConnection]) -> None:
        super().__init__()
        self._connection = connection

    def http_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(self._connection, req)


class _Secure(urllib.request.HTTPSHandler):
    def __init__(self, context: ssl.SSLContext, public: bool) -> None:
        super().__init__(context=context)
        self._verify, self._reach = context, _Outside if public else _Verified

    def https_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(self._reach, req, context=self._verify)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args: Any, **_kwargs: Any) -> None:
        return None  # urllib then raises the 3xx as an HTTPError


def _opener(
    secure: bool, ca_pem: str, plain_anywhere: bool, public: bool
) -> urllib.request.OpenerDirector:
    if not secure:
        # Plain HTTP is for this network, so it never leaves through the way out of it.
        reach = _Anywhere if plain_anywhere else _Inside
        return urllib.request.build_opener(
            urllib.request.ProxyHandler({}), _NoRedirect, _Plain(reach)
        )
    try:
        context = ssl.create_default_context()
        if ca_pem:
            context.load_verify_locations(cadata=ca_pem)
    except (ssl.SSLError, ValueError) as exc:
        raise OutboundError("the certificate authority is not a certificate in PEM form") from exc
    return urllib.request.build_opener(_NoRedirect, _Secure(context, public))


def request(
    method: str,
    url: str,
    *,
    body: bytes | None = None,
    headers: Mapping[str, str] | None = None,
    ca_pem: str = "",
    timeout: float = TIMEOUT_S,
    plain_anywhere: bool = False,
    public_only: bool = False,
    longer: Callable[[bytes], int] | None = None,
) -> Answer:
    """The answer to one request, whatever its status; :class:`OutboundError` when none came. An
    answer is at most :data:`MAX_BYTES`, or what ``longer`` allows on reading its first ones: a
    picture is larger than a sentence (ADR #595)."""
    if not well_formed(url):
        raise OutboundError("that is not an http(s) address")
    host, most = urlsplit(url).netloc, MAX_BYTES
    if public_only and not url.startswith("https:"):
        raise OutboundError(f"{host} is asked for without https, which is for this network alone")
    if public_only and where(host) == "inside":
        raise OutboundError(f"{host} is inside this network")
    req = urllib.request.Request(  # nosec B310 - `well_formed` allows http and https alone
        url, data=body, method=method, headers={"User-Agent": "NetCoreNOC", **(headers or {})}
    )
    opener = _opener(url.startswith("https:"), ca_pem, plain_anywhere, public_only)
    try:
        try:
            with opener.open(req, timeout=timeout) as got:  # nosec B310 - checked above
                status, answered, raw = int(got.status), got.headers, got.read(MAX_BYTES + 1)
                if longer is not None and len(raw) > MAX_BYTES:
                    most = max(most, longer(raw[:64]))
                    raw += got.read(most + 1 - len(raw))
        except urllib.error.HTTPError as exc:
            status, answered, raw = exc.code, exc.headers, exc.read(MAX_BYTES + 1)
    except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
        reason = getattr(exc, "reason", None) or exc
        if isinstance(reason, _RefusedError):
            raise OutboundError(f"{host} {reason}") from exc
        if isinstance(reason, ssl.SSLCertVerificationError):
            raise OutboundError(
                f"{host}'s certificate is not trusted here ({reason.verify_message}): give the "
                "certificate authority that signed it"
            ) from exc
        raise OutboundError(f"{host} did not answer: {reason}") from exc
    if 300 <= status < 400:
        raise OutboundError(f"{host} answered with a redirect, which is not followed")
    if len(raw) > most:
        raise OutboundError(f"{host} answered more than {most // 1024} KiB")
    return Answer(status, {k.lower(): v for k, v in answered.items()}, raw)

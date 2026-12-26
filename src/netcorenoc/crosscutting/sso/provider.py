"""The identity provider itself: its addresses and its keys, and how it is waited for (ADR #570).

Both are read from the provider and held. **How old an answer may be depends on what it is for.**
Finishing a sign-in or checking a logout uses what is held for an hour, and longer while the
provider is silent. *Beginning* a sign-in does not: it sends a person away from this console, so
the provider must have answered in the last ten seconds. One that is down is then said here, beside
the emergency way in, and not by a browser's error page.

Everything here blocks, and :func:`ask` runs it on threads of its own. A provider that accepts a
connection and says nothing holds a thread for ten seconds; on the threads everyone shares it
would hold up what a password sign-in needs, on the one day that sign-in is the only one left.
"""

from __future__ import annotations

import asyncio
import functools
import hashlib
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from netcorenoc.crosscutting.sso import fetch
from netcorenoc.crosscutting.sso.config import SsoConfig

__all__ = ["CACHE_S", "RECENT_S", "Provider", "SsoError", "ask", "discover", "forget", "keys"]

#: What was read is good for this long…
CACHE_S = 3600.0
#: …but a person is sent to the provider only if it answered this recently.
RECENT_S = 10.0
#: The keys are read again when a token names one not seen, at most this often.
KEYS_AGAIN_S = 60.0
#: A provider that did not answer is not asked again for this long: those who wait are told.
SILENT_S = 5.0


class SsoError(Exception):
    """A sign-in that cannot go on. ``code`` picks the sentence a person reads; ``detail`` is for
    the audit row, the log and an admin's test."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class Provider:
    """The parts of a discovery document this uses."""

    issuer: str
    authorization: str
    token: str
    jwks_uri: str
    userinfo: str
    basic_auth: bool
    says_issuer: bool


@dataclass
class _Known:
    provider: Provider
    keys: dict[str, Any]
    read_at: float
    keys_at: float


type _Key = tuple[str, str]

_KNOWN: dict[_Key, _Known] = {}
_SILENT: dict[_Key, tuple[float, str]] = {}
_LOCK = threading.Lock()
_THREADS = ThreadPoolExecutor(max_workers=4, thread_name_prefix="sso")


async def ask[**P, T](call: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
    """Run ``call``, which waits for the provider, on the threads kept for that."""
    work = functools.partial(call, *args, **kwargs)
    return await asyncio.get_running_loop().run_in_executor(_THREADS, work)


def forget() -> None:
    """Hold nothing, as when the process starts."""
    with _LOCK:
        _KNOWN.clear()
        _SILENT.clear()


def _endpoint(document: dict[str, Any], name: str, *, optional: bool = False) -> str:
    value = document.get(name)
    if value is None and optional:
        return ""
    if not isinstance(value, str) or not fetch.acceptable_url(value):
        raise SsoError("provider", f"the provider's discovery document has no usable {name}")
    return value


def _discovered(config: SsoConfig) -> _Known:
    address = config.issuer.rstrip("/") + "/.well-known/openid-configuration"
    document = fetch.get_json(address, ca_pem=config.ca_pem)
    if document.get("issuer") != config.issuer:
        raise SsoError(
            "provider",
            f"the provider calls itself {document.get('issuer')!r}: write the issuer exactly so",
        )
    methods = document.get("token_endpoint_auth_methods_supported", ["client_secret_basic"])
    if not {"client_secret_basic", "client_secret_post"} & set(methods):
        raise SsoError("provider", "the provider accepts no client secret at its token endpoint")
    provider = Provider(
        issuer=config.issuer,
        authorization=_endpoint(document, "authorization_endpoint"),
        token=_endpoint(document, "token_endpoint"),
        jwks_uri=_endpoint(document, "jwks_uri"),
        userinfo=_endpoint(document, "userinfo_endpoint", optional=True),
        basic_auth="client_secret_basic" in methods,
        says_issuer=document.get("authorization_response_iss_parameter_supported") is True,
    )
    found, now = fetch.get_json(provider.jwks_uri, ca_pem=config.ca_pem), time.monotonic()
    return _Known(provider, found, now, now)


def _known(config: SsoConfig, within: float) -> _Known:
    """The provider as read ``within`` that many seconds: held, or read now."""
    key = (config.issuer, hashlib.sha256(config.ca_pem.encode()).hexdigest())
    now = time.monotonic()
    with _LOCK:
        held, silent = _KNOWN.get(key), _SILENT.get(key)
    if held is not None and now - held.read_at < within:
        return held
    if within and silent is not None and now - silent[0] < SILENT_S:
        found, why = None, silent[1]
    else:
        try:
            found, why = _discovered(config), ""
        except fetch.FetchError as exc:
            found, why = None, str(exc)
            with _LOCK:
                _SILENT[key] = (time.monotonic(), why)
    if found is None:
        if held is not None and within >= CACHE_S:
            return held  # a document that was right an hour ago is better than none
        raise SsoError("unreachable", why)
    with _LOCK:
        _KNOWN.clear()  # one provider: what another configuration read is of no more use
        _SILENT.clear()
        _KNOWN[key] = found
    return found


def discover(config: SsoConfig, *, within: float = CACHE_S) -> Provider:
    """The provider's addresses, read ``within`` that many seconds; 0 reads them now (a test)."""
    return _known(config, within).provider


def keys(config: SsoConfig, *, rotated: bool = False) -> dict[str, Any]:
    """The provider's keys. ``rotated`` reads them once more — a token named one not among them —
    and no oftener than :data:`KEYS_AGAIN_S`: anyone can send a token that names a key."""
    known = _known(config, CACHE_S)
    if rotated and time.monotonic() - known.keys_at >= KEYS_AGAIN_S:
        known.keys_at = time.monotonic()
        try:
            known.keys = fetch.get_json(known.provider.jwks_uri, ca_pem=config.ca_pem)
        except fetch.FetchError as exc:
            raise SsoError("unreachable", str(exc)) from exc
    return known.keys

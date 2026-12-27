"""The token a plugin asks for with its own credentials (ADR #585).

OAuth 2.0's client credentials, or whatever the document's ``signin`` says: a request, and where the
token and its seconds are in the answer. A token is kept in this process's memory alone, under a
digest of the request that got it, so a credential changed on the screen never meets the token of
the one before it, and one customer's never meets another's. It is renewed before it ends, and
asked for again when the other side refuses it.

Blocking, as what it calls: in a thread.
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Iterable

from netcorenoc.engine.plugins import call, template
from netcorenoc.engine.plugins.call import CallError
from netcorenoc.engine.plugins.model import SignIn

__all__ = ["token"]

#: How long a token is believed when the other side does not say.
USUAL_S = 300.0
#: The part of its life a token is used for: the clocks differ, and a request takes a while.
USED = 0.9

_kept: dict[str, tuple[str, float]] = {}


def _seconds(said: str) -> float:
    try:
        return float(said)
    except ValueError:
        return USUAL_S


def token(
    signin: SignIn,
    ref: str,
    values: template.Values,
    secrets: Iterable[str],
    *,
    inside: bool,
    refused: str = "",
) -> str:
    """The token to use now, asked for when there is none that still lives. ``refused``: one the
    other side just turned down."""
    request, now = signin.request, time.time()
    body, _kind = call.encoded(request, values)
    login = call.headers(request.headers, request.basic, values)
    asks = repr((ref, call.target(request, values), body, sorted(login.items())))
    name = hashlib.sha256(asks.encode()).hexdigest()
    known, until = _kept.get(name, ("", 0.0))
    if known and until > now and known != refused:
        return known
    taken = call.send(request, signin.reading, values, secrets, inside=inside)
    found = template.written(call.dig(taken.data, signin.token))
    if not found:
        raise CallError("signing in gave no token")
    lasts = _seconds(template.written(call.dig(taken.data, signin.lasts)))
    for old, (_token, end) in tuple(_kept.items()):  # as it is now: other threads sign in too
        if end <= now:
            _kept.pop(old, None)
    _kept[name] = (found, now + lasts * USED)
    return found

"""A browser sent to the identity provider, and back (ADR #570).

A flow is two random values. The **state** travels in the addresses, and the **binder** only in a
cookie of the browser that began — `HttpOnly`, `SameSite=Lax` (the provider's redirect is another
site's navigation, which a `Strict` cookie would not survive) and scoped to the one route that
reads it. The database holds the digest of each; the PKCE verifier and the nonce are derived from
the binder (`oidc.derived`). Whoever has only one of the two — a log, a copied address, a database
dump — can finish nothing.
"""

from __future__ import annotations

import logging
import secrets
import time
from typing import Any
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, Response

from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.perimeter import _client_ip
from netcorenoc.crosscutting.identity import auth
from netcorenoc.crosscutting.sso import oidc, provider
from netcorenoc.crosscutting.sso.config import SsoConfig

log = logging.getLogger("netcorenoc")

__all__ = ["FLOW_TTL_S", "begin", "cookie_of", "session_hash", "taken"]

#: How long a person has at the provider: a password, a phone, perhaps a new authenticator.
FLOW_TTL_S = 10 * 60.0
NO_ANSWER = "the sign-in service is not answering; try again in a moment"


def cookie_of(state: str) -> str:
    """The binder's cookie, named after its flow: two tabs may be at the provider at once."""
    return f"netcorenoc_sso_{auth.hash_token(state)[:12]}"


def session_hash(request: Request) -> str:
    """The caller's own session, which a confirmation or a test is tied to; 403 for a token."""
    cookie = request.cookies.get(auth.COOKIE_NAME)
    if not cookie:
        raise HTTPException(status_code=403, detail="a person does this, signed in")
    return auth.hash_token(cookie)


async def begin(
    ctx: AppContext,
    request: Request,
    response: Response,
    config: SsoConfig,
    purpose: str,
    *,
    principal: auth.Principal | None = None,
    again: bool = False,
) -> dict[str, Any]:
    """Start a flow: the address to send the browser to and, for a confirmation or a test, the
    handle the waiting page asks about. 502 when the provider does not answer."""
    try:
        within = 0.0 if purpose == "test" else provider.RECENT_S
        there = await provider.ask(provider.discover, config, within=within)
    except provider.SsoError as exc:
        # The reason names addresses inside the network: for the log, and for an admin's test.
        log.warning("single sign-on: %s", exc.detail)
        said = exc.detail if purpose == "test" else NO_ANSWER
        raise HTTPException(status_code=502, detail=said) from exc
    state, binder, now = secrets.token_urlsafe(32), secrets.token_urlsafe(32), time.time()
    handle = secrets.token_urlsafe(32) if principal is not None else None
    async with ctx.write_txn():
        await ctx.store.create_sso_flow(
            auth.hash_token(state),
            auth.hash_token(binder),
            purpose,
            now,
            now + FLOW_TTL_S,
            _client_ip(request),
            user_id=principal.user_id if principal is not None else None,
            session_hash=session_hash(request) if principal is not None else None,
            handle_hash=auth.hash_token(handle) if handle else None,
            draft=config if purpose == "test" else None,
        )
    response.set_cookie(
        cookie_of(state),
        binder,
        max_age=int(FLOW_TTL_S),
        path=urlsplit(config.redirect_uri).path,
        httponly=True,
        samesite="lax",
        secure=ctx.tls_enabled or request.url.scheme == "https",
    )
    url = oidc.authorize_url(config, there, state=state, binder=binder, again=again)
    return {"url": url, **({"flow": handle} if handle else {})}


async def taken(ctx: AppContext, request: Request, now: float) -> tuple[dict[str, Any], str] | None:
    """The flow this browser came back with, taken — and its binder; None when there is none."""
    state = request.query_params.get("state", "")
    binder = request.cookies.get(cookie_of(state), "")
    if not (0 < len(state) <= 128 and 0 < len(binder) <= 128 and binder.isascii()):
        return None
    async with ctx.write_txn():
        flow = await ctx.store.take_sso_flow(auth.hash_token(state), auth.hash_token(binder), now)
    return (flow, binder) if flow is not None else None

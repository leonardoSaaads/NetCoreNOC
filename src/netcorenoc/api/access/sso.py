"""Signing in through the identity provider, and confirming an act with it (ADRs #570, #573).

* ``POST /api/login/sso`` — begin (public): the address to send the browser to.
* ``GET /api/login/sso/callback`` — the provider sends the browser back here. A sign-in opens the
  session and lands on the console; a confirmation or a test records how it went and lands on a
  page that closes itself. **A refusal never shows the provider's words**: the address carries one
  of `REFUSED`'s codes, the console has a sentence for each, and the audit row has the reason.
* ``POST /api/login/sso/logout`` — the provider's back-channel logout (public; the signed logout
  token is the caller's identity).
* ``POST /api/me/sso/confirm`` — a person proves who they are again, at the provider.
* ``POST /api/me/sso/flow`` — how a confirmation or a test this session began stands.

The session cookie stays ``SameSite=Strict`` (ADR #445's reasoning is unchanged): the browser does
not send it on the redirect the provider caused, and nothing on the page it lands on needs it —
the console's own first request, from this site, carries it.
"""

from __future__ import annotations

import logging
import time
from typing import Any
from urllib.parse import parse_qs

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse

from netcorenoc.api.access import sso_flow, sso_people
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.core.perimeter import RateLimiter, _client_ip
from netcorenoc.api.models.sso import SsoFlowIn, SsoStartIn
from netcorenoc.crosscutting.identity import auth
from netcorenoc.crosscutting.sso import oidc
from netcorenoc.crosscutting.sso.config import SsoConfig, fingerprint
from netcorenoc.crosscutting.sso.oidc import SignedIn
from netcorenoc.crosscutting.sso.provider import SsoError, ask
from netcorenoc.crosscutting.sso.rules import access_for

log = logging.getLogger("netcorenoc")

#: What the address of a refused sign-in may say; `ui/app/signin/sso.js` has a sentence for each.
REFUSED = frozenset(
    {
        "expired",  # too long, already used, or begun in another browser
        "refused",  # the person, or the provider's policy, said no there
        "provider",  # the provider, or what is configured about it, is at fault
        "unreachable",
        "invalid",  # an answer that could not be trusted
        "username",
        "second-factor",
        "conflict",  # an account with a password has that name
        "disabled",
        "no-access",
    }
)
DONE = "/sso-done.html"
OFF = "single sign-on is not switched on"
#: Per client address: a control room behind one NAT signs in at once when a shift begins.
START_CAPACITY, START_REFILL = 60.0, 1.0
#: The provider calls from a few addresses, once per person signing out.
LOGOUT_CAPACITY, LOGOUT_REFILL = 60.0, 2.0


def _refused_by_provider(request: Request) -> None:
    """The provider sent the browser back with an error instead of a code (RFC 6749 §4.1.2.1)."""
    error = request.query_params.get("error")
    if error is None:
        return
    said = "".join(c for c in request.query_params.get("error_description", "") if c.isprintable())
    detail = f"the provider answered {error[:64]!r}: {said[:300]}"
    raise SsoError("refused" if error == "access_denied" else "provider", detail)


def _report(config: SsoConfig, signed: SignedIn, asked_at: float) -> dict[str, Any]:
    """What a test shows an admin: everything the provider said, and what it would do here."""
    access = access_for(config.rules, signed.groups or ())
    return {
        "username": signed.username,
        "name": signed.name,
        "email": signed.email,
        "groups": None if signed.groups is None else list(signed.groups),
        "second_factor": signed.second_factor,
        "confirms": _fresh(signed, asked_at),
        "role": access.role if access else None,
    }


def _fresh(signed: SignedIn, asked_at: float) -> bool:
    """Did the person authenticate after being asked to — by the provider's own word for when? A
    provider that ignores the request sends an older time, or none: either is a no."""
    return signed.signed_at is not None and signed.signed_at >= asked_at - oidc.LEEWAY_S


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the single sign-on routes on `app`."""
    store, security = ctx.store, ctx.security
    audit_row, write_txn = ctx.perimeter.audit_row, ctx.write_txn
    route = DeclaredRoutes(app)
    starts = RateLimiter(START_CAPACITY, START_REFILL)
    logouts = RateLimiter(LOGOUT_CAPACITY, LOGOUT_REFILL)

    async def switched_on() -> SsoConfig:
        async with store.reading():
            config = await store.sso_config()
        if not config.enabled:
            raise HTTPException(status_code=409, detail=OFF)
        return config

    async def finished(config: SsoConfig, request: Request, binder: str) -> SignedIn:
        _refused_by_provider(request)
        code = request.query_params.get("code", "")
        if not 0 < len(code) <= 4096:
            raise SsoError("invalid", "the provider sent the browser back with no code")
        issuer = request.query_params.get("iss")
        return await ask(oidc.finish, config, code=code, binder=binder, issuer=issuer)

    @route.post("/api/login/sso")
    async def begin_sign_in(
        body: SsoStartIn, request: Request, response: Response
    ) -> dict[str, Any]:
        """Where to send the browser to sign in."""
        if not starts.allow(_client_ip(request), time.monotonic()):
            raise HTTPException(status_code=429, detail="too many requests; try again later")
        config = await switched_on()
        return await sso_flow.begin(ctx, request, response, config, "sign-in", again=body.again)

    @route.get("/api/login/sso/callback")
    async def callback(request: Request) -> Response:
        """The browser, back from the provider."""
        now = time.time()
        if not starts.allow(_client_ip(request), time.monotonic()):
            raise HTTPException(status_code=429, detail="too many requests; try again later")
        found = await sso_flow.taken(ctx, request, now)
        if found is None:
            return _land(request, "/#/sso/expired")
        flow, binder = found
        if flow["purpose"] == "sign-in":
            return await _sign_in(request, flow, binder, now)
        await _answer(request, flow, binder)
        return _land(request, DONE)

    def _land(request: Request, where: str) -> RedirectResponse:
        """On to ``where``, the flow's cookie gone."""
        answer = RedirectResponse(where, status_code=303)
        name = sso_flow.cookie_of(request.query_params.get("state", ""))
        answer.delete_cookie(name, path=request.url.path)
        return answer

    async def _sign_in(request: Request, flow: dict[str, Any], binder: str, now: float) -> Response:
        signed: SignedIn | None = None
        source_ip = _client_ip(request)
        try:
            config = await switched_on()
            signed = await finished(config, request, binder)
            by = sso_people.By(request, signed.username)
            async with write_txn():
                await store.drop_sso_flow(flow["state_hash"])
                try:
                    person = await sso_people.admit(ctx, by, config, signed, now)
                except SsoError:
                    await store.commit()  # the groups that take the access away stand
                    raise
                uid, name = int(person["id"]), str(person["username"])
                token = await auth.open_session(store, uid, source_ip, now, sso_sid=signed.sid)
                principal = auth.Principal(name, str(person["role"]), "session", uid)
                await audit_row(
                    request,
                    principal,
                    "login.ok",
                    "ok",
                    object_type="user",
                    object_id=str(uid),
                    details={"via": "sso", "second_factor": signed.second_factor or "provider"},
                )
        except (SsoError, HTTPException) as exc:
            code = exc.code if isinstance(exc, SsoError) else "provider"
            who = signed.username if signed else "-"
            log.warning("single sign-on refused %r from %s: %s", who, source_ip, exc.detail)
            async with write_txn():
                await audit_row(
                    request,
                    None,
                    "login.fail",
                    "denied",
                    actor=who,
                    object_type="user",
                    object_id=who,
                    details={"via": "sso", "reason": code, "detail": exc.detail},
                )
            return _land(request, f"/#/sso/{code if code in REFUSED else 'provider'}")
        answer = _land(request, "/")
        answer.set_cookie(
            auth.COOKIE_NAME,
            token,
            httponly=True,
            samesite="strict",
            path="/",
            secure=ctx.tls_enabled or request.url.scheme == "https",
        )
        return answer

    async def _answer(request: Request, flow: dict[str, Any], binder: str) -> None:
        """A confirmation's or a test's end, kept for the page that waits for it."""
        test = flow["purpose"] == "test"
        try:
            config = flow["draft"] if test else await switched_on()
            signed = await finished(config, request, binder)
            outcome: dict[str, Any] = {"status": "ok"}
            if test:
                outcome["fingerprint"] = fingerprint(config)
                outcome["said"] = _report(config, signed, float(flow["created_at"]))
            else:
                outcome["second_factor"] = await _confirmed(config, signed, flow)
        except (SsoError, HTTPException) as exc:
            code = exc.code if isinstance(exc, SsoError) else "provider"
            outcome = {"status": "refused", "code": code, "detail": exc.detail}
        async with write_txn():
            await store.end_sso_flow(flow["state_hash"], outcome, time.time())
            if test or outcome["status"] == "ok":
                return  # a test is its admin's row, and a confirmation is the act's
            user = await store.get_user(int(flow["user_id"]))
            await audit_row(
                request,
                None,
                "login.fail",
                "denied",
                actor=str(user["username"]) if user else "-",
                object_type="user",
                object_id=str(flow["user_id"]),
                details={"via": "sso", "for": "a confirmation", "reason": outcome["code"]},
            )

    async def _confirmed(config: SsoConfig, signed: SignedIn, flow: dict[str, Any]) -> str:
        """How the person proved a second factor — once the provider shows that **they**, and not
        whoever it remembers, authenticated **after** this was asked."""
        async with store.reading():
            person = await store.sso_person(int(flow["user_id"]))
        if person is None or person["subject"] != signed.subject:
            raise SsoError("mismatch", "someone else signed in at the provider")
        if not _fresh(signed, float(flow["created_at"])):
            raise SsoError(
                "not-fresh",
                "the provider did not ask for the credentials again, or does not say when it did "
                "(the auth_time claim)",
            )
        if signed.second_factor is None and config.second_factor == "proved":
            raise SsoError("second-factor", "the sign-in does not say a second factor was used")
        return signed.second_factor or "provider"

    @route.post("/api/me/sso/confirm")
    async def begin_confirmation(
        request: Request, response: Response, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Begin confirming who the caller is, at the provider: where to send the new window, and
        the handle the act then carries."""
        config = await switched_on()
        async with store.reading():
            person = await store.sso_person(int(principal.user_id or 0))
        if person is None:
            raise HTTPException(status_code=409, detail="confirm with your password and code")
        return await sso_flow.begin(
            ctx, request, response, config, "step-up", principal=principal, again=True
        )

    @route.post("/api/me/sso/flow")
    async def flow_outcome(
        body: SsoFlowIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """``waiting``, ``ok`` or ``refused`` with the reason; 404 once it expired, or for a flow
        of anyone else's."""
        async with store.reading():
            found = await store.sso_flow_outcome(
                auth.hash_token(body.flow),
                int(principal.user_id or 0),
                sso_flow.session_hash(request),
                time.time(),
            )
        if found is None:
            raise HTTPException(status_code=404, detail="that window took too long; start again")
        return found["outcome"] or {"status": "waiting"}

    @route.post("/api/login/sso/logout")
    async def provider_logout(request: Request) -> Response:
        """OpenID Connect Back-Channel Logout: the person signed out at the provider."""
        if not logouts.allow(_client_ip(request), time.monotonic()):
            raise HTTPException(status_code=429, detail="too many requests; try again later")
        config = await switched_on()
        form = parse_qs((await request.body()).decode("ascii", "replace"))
        try:
            subject, sid = await ask(oidc.logged_out, config, form.get("logout_token", [""])[0])
        except SsoError as exc:
            log.warning("back-channel logout refused from %s: %s", _client_ip(request), exc.detail)
            return JSONResponse({"error": "invalid_request"}, status_code=400)
        async with write_txn():
            ended = await store.end_sso_sessions(sid=sid) if sid else 0
            if not ended and subject:
                ended = await store.end_sso_sessions(subject=subject)
            if ended:
                await audit_row(
                    request,
                    None,
                    "logout",
                    "ok",
                    actor="sso",
                    details={"by": "the provider", "sessions_ended": ended},
                )
        return Response(status_code=200)

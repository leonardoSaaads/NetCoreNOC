"""OpenID Connect: the authorization-code flow with PKCE, as a confidential client (ADR #570).

RFC 9700's profile and nothing beside it: `response_type=code`, PKCE with S256, a `state` the
browser that began must bring back with its cookie, a `nonce` inside the signed ID token, the
issuer compared exactly, the redirect address fixed by configuration. There is no implicit or
hybrid response, no token in a URL fragment and no public client.

**What is checked here is who signed and for whom** (OpenID Connect Core §3.1.3.7). Whether that
person may come in — the second factor, how long ago they authenticated, their groups — is asked
by the caller of the :class:`SignedIn` this returns, so that a *test* can show an admin everything
the provider said even when the answer would be no.

Everything that talks to the provider blocks: callers go through `provider.ask`.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

from netcorenoc.crosscutting.mailing import mail
from netcorenoc.crosscutting.sso import fetch, jose
from netcorenoc.crosscutting.sso.config import SsoConfig
from netcorenoc.crosscutting.sso.provider import Provider, SsoError, discover, keys

__all__ = [
    "LEEWAY_S",
    "SignedIn",
    "authorize_url",
    "derived",
    "finish",
    "logged_out",
]

log = logging.getLogger("netcorenoc")

#: How far the two clocks may disagree.
LEEWAY_S = 60.0
MAX_GROUPS = 1000
MAX_NAME = 120
LOGOUT_EVENT = "http://schemas.openid.net/event/backchannel-logout"
#: RFC 8176 values that say more than a password was used.
STRONG_AMR = frozenset(
    {"mfa", "mca", "otp", "hwk", "swk", "sc", "pop", "sms", "tel"}
    | {"fpt", "face", "iris", "retina", "vbm"}
)


@dataclass(frozen=True)
class SignedIn:
    """Who a verified ID token says the person is."""

    subject: str
    username: str
    name: str | None
    email: str | None
    #: None when the token carries no groups at all, which is not the same as being in none.
    groups: tuple[str, ...] | None
    #: What showed a second factor (``amr:otp``, ``acr:2``), or None.
    second_factor: str | None
    signed_at: float | None
    sid: str | None


def derived(binder: str, use: str) -> str:
    """The PKCE verifier and the nonce of one flow, from the cookie only its browser holds: what
    the database keeps cannot finish a sign-in, and neither can what the address bar showed."""
    digest = hmac.new(binder.encode("ascii"), use.encode("ascii"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _signed(config: SsoConfig, token: str) -> dict[str, Any]:
    """The token's claims once one of the provider's keys checks — the keys it has now, when it
    names one not seen before."""
    try:
        try:
            return jose.verify(token, keys(config))
        except jose.UnknownKeyError:
            return jose.verify(token, keys(config, rotated=True))
    except jose.TokenError as exc:
        raise SsoError("invalid", str(exc)) from exc


def _verified(config: SsoConfig, token: str) -> dict[str, Any]:
    """The token's claims, once signed by the provider for this client and not expired."""
    claims = _signed(config, token)
    audience = claims.get("aud")
    audiences = audience if isinstance(audience, list) else [audience]
    if claims.get("iss") != config.issuer:
        raise SsoError("invalid", f"issued by {claims.get('iss')!r}, not {config.issuer!r}")
    if config.client_id not in audiences:
        raise SsoError("invalid", "issued to another application")
    if claims.get("azp", config.client_id) != config.client_id or (
        len(audiences) > 1 and "azp" not in claims
    ):
        raise SsoError("invalid", "issued to several applications, and not to this one")
    return claims


def _instant(claims: dict[str, Any], name: str) -> float | None:
    value = claims.get(name)
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


# -- the flow ----------------------------------------------------------------------------------


def authorize_url(
    config: SsoConfig, provider: Provider, *, state: str, binder: str, again: bool
) -> str:
    """Where the browser goes. ``again`` asks for the credentials even if the provider remembers
    the person: a confirmation, a test, and the first sign-in after signing out here."""
    challenge = hashlib.sha256(derived(binder, "verifier").encode("ascii")).digest()
    query = {
        "response_type": "code",
        "client_id": config.client_id,
        "redirect_uri": config.redirect_uri,
        "scope": " ".join(dict.fromkeys(["openid", "profile", "email", *config.scopes.split()])),
        "state": state,
        "nonce": derived(binder, "nonce"),
        "code_challenge": base64.urlsafe_b64encode(challenge).rstrip(b"=").decode("ascii"),
        "code_challenge_method": "S256",
    }
    if config.acr:
        query["acr_values"] = config.acr
    if again:
        query.update(prompt="login", max_age="0")
    joint = "&" if "?" in provider.authorization else "?"
    return provider.authorization + joint + urlencode(query)


def _tokens(config: SsoConfig, provider: Provider, code: str, binder: str) -> dict[str, Any]:
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": config.redirect_uri,
        "code_verifier": derived(binder, "verifier"),
    }
    basic = (config.client_id, config.client_secret) if provider.basic_auth else None
    if basic is None:
        form.update(client_id=config.client_id, client_secret=config.client_secret)
    try:
        status, answer = fetch.post_form(provider.token, form, ca_pem=config.ca_pem, basic=basic)
    except fetch.FetchError as exc:
        raise SsoError("unreachable", str(exc)) from exc
    if status != 200 or not isinstance(answer.get("id_token"), str):
        said = answer.get("error_description") or answer.get("error") or f"HTTP {status}"
        raise SsoError("provider", f"the provider refused the code: {str(said)[:300]}")
    return answer


def _claim(claims: dict[str, Any], path: str) -> Any:
    """A claim by its name — or, when no claim has that name, by a path of names (`a.b.c`), which
    is where Keycloak keeps a client's roles."""
    if path in claims:
        return claims[path]
    value: Any = claims
    for part in path.split("."):
        value = value.get(part) if isinstance(value, dict) else None
    return value


def _groups(claims: dict[str, Any], path: str) -> tuple[str, ...] | None:
    value = _claim(claims, path)
    if isinstance(value, str):  # some providers send a lone group bare
        value = [value]
    if not isinstance(value, list):
        return None
    named = [g.strip() for g in value if isinstance(g, str) and 0 < len(g.strip()) <= 256]
    return tuple(dict.fromkeys(named))[:MAX_GROUPS]


def _second_factor(claims: dict[str, Any], acr: str) -> str | None:
    methods = claims.get("amr")
    strong = [m for m in methods if m in STRONG_AMR] if isinstance(methods, list) else []
    if strong:
        return f"amr:{strong[0]}"
    given = claims.get("acr")
    return f"acr:{given}" if isinstance(given, str) and given in acr.split() else None


def _line(value: Any, limit: int) -> str | None:
    """One printable line of at most ``limit`` characters, or None."""
    if not isinstance(value, str):
        return None
    return "".join(ch for ch in value if ch.isprintable()).strip()[:limit].strip() or None


def _with_userinfo(
    config: SsoConfig, provider: Provider, claims: dict[str, Any], access_token: Any
) -> dict[str, Any]:
    """The claims, completed from the userinfo endpoint when the ID token lacks one that is needed:
    several providers keep the groups out of it. The ID token's own always win."""
    needed = (config.username_claim, config.groups_claim)
    if all(_claim(claims, n) is not None for n in needed) or not provider.userinfo:
        return claims
    if not isinstance(access_token, str):
        return claims
    try:
        more = fetch.get_json(provider.userinfo, ca_pem=config.ca_pem, bearer=access_token)
    except fetch.FetchError as exc:
        log.warning("single sign-on: the userinfo endpoint was not read: %s", exc)
        return claims
    # OpenID Connect Core §5.3.2: another subject's answer must not be used.
    return {**more, **claims} if more.get("sub") == claims["sub"] else claims


def finish(
    config: SsoConfig,
    *,
    code: str,
    binder: str,
    issuer: str | None,
    clock: Callable[[], float] = time.time,
) -> SignedIn:
    """Exchange the code the browser brought back, and say who the provider signed in."""
    provider = discover(config)
    # RFC 9207: the response says who answered. Absent is a refusal only of a provider that
    # declares it always says so.
    if (issuer is None and provider.says_issuer) or issuer not in (None, provider.issuer):
        raise SsoError("invalid", f"the answer came from {issuer!r}, not {provider.issuer!r}")
    tokens = _tokens(config, provider, code, binder)
    claims, now = _verified(config, tokens["id_token"]), clock()
    expires, issued = _instant(claims, "exp"), _instant(claims, "iat")
    if expires is None or issued is None:
        raise SsoError("invalid", "the token does not say when it was issued or expires")
    if now > expires + LEEWAY_S or issued > now + LEEWAY_S:
        raise SsoError(
            "invalid", "the token is not valid now: compare this server's clock with the provider's"
        )
    if not hmac.compare_digest(
        str(claims.get("nonce", "")).encode(), derived(binder, "nonce").encode()
    ):
        raise SsoError("invalid", "the token answers another sign-in")
    subject = claims.get("sub")
    if not isinstance(subject, str) or not 0 < len(subject) <= 255:
        raise SsoError("invalid", "the token names nobody")
    claims = _with_userinfo(config, provider, claims, tokens.get("access_token"))
    username = _claim(claims, config.username_claim)
    if not isinstance(username, str) or not usable_name(username):
        raise SsoError(
            "username",
            f"the claim {config.username_claim!r} holds no usable username (1 to {MAX_NAME} "
            "characters, no spaces)",
        )
    email = claims.get("email")
    trusted = claims.get("email_verified") is not False
    return SignedIn(
        subject=subject,
        username=username,
        name=_line(claims.get("name"), 80),
        email=email if isinstance(email, str) and trusted and mail.valid_address(email) else None,
        groups=_groups(claims, config.groups_claim),
        second_factor=_second_factor(claims, config.acr),
        signed_at=_instant(claims, "auth_time"),
        sid=_line(claims.get("sid"), 255),
    )


def usable_name(name: str) -> bool:
    """A username a provider may give: one word, printable, not longer than the log's columns."""
    return 0 < len(name) <= MAX_NAME and name.isprintable() and not any(c.isspace() for c in name)


def logged_out(
    config: SsoConfig, token: str, *, clock: Callable[[], float] = time.time
) -> tuple[str | None, str | None]:
    """``(subject, sid)`` a back-channel logout token names (OpenID Connect Back-Channel Logout
    §2.6). Refused unless it is one: an ID token must not be able to sign anyone out."""
    claims, now = _verified(config, token), clock()
    issued, expires = _instant(claims, "iat"), _instant(claims, "exp")
    events = claims.get("events")
    if not isinstance(events, dict) or LOGOUT_EVENT not in events or "nonce" in claims:
        raise SsoError("invalid", "this is not a logout token")
    if issued is None or not now - 600 <= issued <= now + LEEWAY_S:
        raise SsoError("invalid", "the logout token is not recent")
    if expires is not None and now > expires + LEEWAY_S:
        raise SsoError("invalid", "the logout token expired")
    subject, sid = _line(claims.get("sub"), 255), _line(claims.get("sid"), 255)
    if subject is None and sid is None:
        raise SsoError("invalid", "the logout token names nobody")
    return subject, sid

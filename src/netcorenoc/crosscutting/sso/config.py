"""The identity provider this appliance trusts, its groups, and who may still use a password.

One provider (ADR #570): a second one is a second party that can say "this is your admin", and a
company that has several identity sources joins them in a broker — Keycloak, or its own — which is
also how a SAML provider is used here.

Kept as one sealed document in `meta`, like the mail server's: the client secret is in it. The
connection is **never saved untested while people sign in through it**: `fingerprint` covers every
field that can break a sign-in, `proven` is the one a test sign-in passed with, and
`api/settings/sso.py` refuses to turn on anything else.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, replace
from typing import Any

from netcorenoc.crosscutting.rbac import ROLE_RANK
from netcorenoc.crosscutting.sso.fetch import acceptable_url
from netcorenoc.crosscutting.sso.rules import GroupRule

__all__ = [
    "CALLBACK_PATH",
    "META_KEY",
    "SsoConfig",
    "fingerprint",
    "from_document",
    "problems",
    "public_view",
    "to_document",
]

META_KEY = "config.sso"
CALLBACK_PATH = "/api/login/sso/callback"
LOGOUT_PATH = "/api/login/sso/logout"
SCIM_PATH = "/api/scim/v2"
#: ``proved``: the sign-in must say a second factor was used. ``provider``: the provider is trusted
#: to have asked for one — for the many that never say.
SECOND_FACTOR = ("proved", "provider")
#: Who may sign in with a password: everyone who has one, or the super admin alone (ADR #574).
PASSWORDS = ("everyone", "emergency")
MAX_RULES = 100
MAX_CA = 32 * 1024


@dataclass(frozen=True)
class SsoConfig:
    enabled: bool = False
    #: What the button on the sign-in screen says: "Sign in with <name>".
    name: str = ""
    issuer: str = ""
    client_id: str = ""
    client_secret: str = ""
    ca_pem: str = ""
    #: Where browsers reach this console; the redirect address is built from it, never from a
    #: request's `Host` header, which an attacker controls.
    public_url: str = ""
    #: Asked for beside ``openid profile email``.
    scopes: str = ""
    username_claim: str = "preferred_username"
    groups_claim: str = "groups"
    second_factor: str = "proved"
    #: Asked for (`acr_values`), and accepted as the proof of a second factor.
    acr: str = ""
    passwords: str = "everyone"
    rules: tuple[GroupRule, ...] = ()
    #: The fingerprint a test sign-in passed with.
    proven: str = ""
    #: SCIM's own token (ADR #572): its SHA-256, and when it was made.
    scim_hash: str = ""
    scim_since: float = 0.0

    @property
    def redirect_uri(self) -> str:
        return self.public_url.rstrip("/") + CALLBACK_PATH

    @property
    def emergency_only(self) -> bool:
        """Only the super admin may use a password — while single sign-on is on to be used."""
        return self.enabled and self.passwords == "emergency"


#: Every field a wrong value of which stops people signing in, or lets the wrong ones in.
_CONNECTION = (
    "issuer",
    "client_id",
    "client_secret",
    "ca_pem",
    "public_url",
    "scopes",
    "username_claim",
    "groups_claim",
    "second_factor",
    "acr",
)


def fingerprint(config: SsoConfig) -> str:
    """What was tested, in one digest: equal exactly when every connection field is."""
    text = json.dumps([getattr(config, name) for name in _CONNECTION])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def to_document(config: SsoConfig) -> str:
    return json.dumps({"version": 1, **asdict(config)}, sort_keys=True, separators=(",", ":"))


def _rule(raw: dict[str, Any]) -> GroupRule:
    def plane(name: str) -> tuple[int, ...] | None:
        value = raw.get(name)
        return None if value is None else tuple(int(v) for v in value)

    return GroupRule(str(raw["group"]), str(raw["role"]), plane("brokers"), plane("customers"))


def from_document(text: str | None) -> SsoConfig:
    """The stored configuration. One that cannot be read is **off** — nobody signs in through it,
    and passwords work for everyone who has one — never half-understood."""
    if not text:
        return SsoConfig()
    try:
        raw = json.loads(text)
        fields = {k: raw[k] for k in SsoConfig.__dataclass_fields__ if k in raw}
        fields["rules"] = tuple(_rule(r) for r in raw.get("rules", ()))
        return replace(SsoConfig(), **fields)
    except ValueError, TypeError, KeyError, AttributeError:
        return SsoConfig()


def _rule_problems(rules: tuple[GroupRule, ...]) -> list[str]:
    out = []
    names = [rule.group for rule in rules]
    if len(rules) > MAX_RULES:
        out.append(f"at most {MAX_RULES} groups")
    if any(not n or len(n) > 256 or not n.isprintable() or n != n.strip() for n in names):
        out.append("a group's name is one line of 1 to 256 characters")
    if len(set(names)) != len(names):
        out.append("each group once: give it the higher role")
    if any(rule.role not in ROLE_RANK for rule in rules):
        out.append("a role is viewer, editor or admin")
    return out


def problems(config: SsoConfig) -> list[str]:
    """Why this configuration cannot be used — each a sentence; empty when it can."""
    out = []
    if not acceptable_url(config.issuer) or "?" in config.issuer:
        out.append("the issuer is an https address, as the provider writes it")
    if not acceptable_url(config.public_url) or "?" in config.public_url:
        out.append(
            "this console's address must be https (http only on localhost): the provider sends "
            "people back to it"
        )
    if not config.client_id:
        out.append("the client ID is missing")
    if not config.client_secret:
        out.append("the client secret is missing")
    if not config.name:
        out.append("give the provider a name: the sign-in button says it")
    if len(config.ca_pem) > MAX_CA:
        out.append("the certificate authority is too long")
    if not config.username_claim or not config.groups_claim:
        out.append("name the claims that hold the username and the groups")
    if config.second_factor not in SECOND_FACTOR or config.passwords not in PASSWORDS:
        out.append("unknown choice")
    if config.enabled and not config.rules:
        out.append("no group gives a role: nobody could sign in")
    return out + _rule_problems(config.rules)


def public_view(config: SsoConfig) -> dict[str, Any]:
    """What the settings screen shows: everything but the secret and the token, which it learns
    only the existence of."""
    out = asdict(config)
    for hidden in ("client_secret", "proven", "scim_hash", "scim_since"):
        out.pop(hidden)
    return {
        **out,
        "client_secret_set": bool(config.client_secret),
        "tested": bool(config.proven) and config.proven == fingerprint(config),
        # What the provider is given, after this console's address: the form shows them before the
        # first save, for the address being typed.
        "paths": {"redirect": CALLBACK_PATH, "logout": LOGOUT_PATH, "scim": SCIM_PATH},
        "scim": {"token_set": bool(config.scim_hash), "since": config.scim_since or None},
    }

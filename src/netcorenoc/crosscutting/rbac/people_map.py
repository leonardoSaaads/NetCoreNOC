"""Everyone's accounts and how they sign in: the capability each route requires, its scope posture,
and the doors an identity provider comes through (ADRs #570-#574).

Split from `route_map.py` at the 400-line guard, as `account_map.py` was (the caller's *own*
account). `route_map.py` folds these three into the tables every check reads; nothing else reads
them. Managing people is an administrator's, so nearly every posture is `admin_only`.
"""

from __future__ import annotations

from typing import Literal

PEOPLE_PUBLIC_ROUTES: frozenset[tuple[str, str]] = frozenset(
    {
        # ADR #570: beginning a sign-in at the provider, and the browser coming back from it: the
        # caller is nobody yet, and one random value in the address and another in that browser's
        # cookie tie the two together.
        ("POST", "/api/login/sso"),
        ("GET", "/api/login/sso/callback"),
        # The provider itself, saying someone signed out there: a token it signed is its identity.
        ("POST", "/api/login/sso/logout"),
        # ADR #572: SCIM. No person or account calls it: the provisioning token is the caller's
        # identity, compared in constant time in the handler, and it opens these routes alone.
        ("GET", "/api/scim/v2/ServiceProviderConfig"),
        ("GET", "/api/scim/v2/ResourceTypes"),
        ("GET", "/api/scim/v2/Schemas"),
        ("GET", "/api/scim/v2/Users"),
        ("POST", "/api/scim/v2/Users"),
        ("GET", "/api/scim/v2/Users/{uid}"),
        ("PUT", "/api/scim/v2/Users/{uid}"),
        ("PATCH", "/api/scim/v2/Users/{uid}"),
        ("DELETE", "/api/scim/v2/Users/{uid}"),
        ("GET", "/api/scim/v2/Groups"),
        ("POST", "/api/scim/v2/Groups"),
        ("GET", "/api/scim/v2/Groups/{gid}"),
        ("PUT", "/api/scim/v2/Groups/{gid}"),
        ("PATCH", "/api/scim/v2/Groups/{gid}"),
        ("DELETE", "/api/scim/v2/Groups/{gid}"),
    }
)

PEOPLE_ROUTE_PERMISSIONS: dict[tuple[str, str], str] = {
    ("GET", "/api/users"): "users.manage",
    ("POST", "/api/users"): "users.manage",
    # Round 4: deleting a person asks the admin to step up, as removing a broker does.
    ("POST", "/api/users/{uid}/delete"): "users.manage",
    ("POST", "/api/users/{uid}/role"): "users.manage",
    ("POST", "/api/users/{uid}/profile"): "users.manage",
    ("POST", "/api/users/{uid}/password-reset"): "users.manage",
    # ADR #482: forget someone else's authenticator (lost phone and recovery codes).
    ("POST", "/api/users/{uid}/two-factor/reset"): "users.manage",
    ("POST", "/api/users/{uid}/avatar"): "users.manage",
    ("DELETE", "/api/users/{uid}/avatar"): "users.manage",
    # ADR #571: whether an account signs in through the provider or with a password (step-up).
    ("POST", "/api/users/{uid}/sign-in"): "users.manage",
    # ADR #573: the caller proves who they are at the provider, and asks how that went.
    ("POST", "/api/me/sso/confirm"): "self.read",
    ("POST", "/api/me/sso/flow"): "self.read",
    # ADR #570: which provider is trusted, a test of it, and the token its provisioning uses.
    ("GET", "/api/sso"): "config.read",
    ("POST", "/api/sso"): "config.write",
    ("POST", "/api/sso/test"): "config.write",
    ("POST", "/api/sso/scim-token"): "config.write",
    ("DELETE", "/api/sso/scim-token"): "config.write",
}

PEOPLE_ROUTE_SCOPE: dict[tuple[str, str], Literal["scoped", "unscoped", "admin_only"]] = {
    ("GET", "/api/users"): "admin_only",
    ("POST", "/api/users"): "admin_only",
    ("POST", "/api/users/{uid}/delete"): "admin_only",
    ("POST", "/api/users/{uid}/role"): "admin_only",
    ("POST", "/api/users/{uid}/profile"): "admin_only",
    ("POST", "/api/users/{uid}/password-reset"): "admin_only",
    ("POST", "/api/users/{uid}/two-factor/reset"): "admin_only",
    ("POST", "/api/users/{uid}/avatar"): "admin_only",
    ("DELETE", "/api/users/{uid}/avatar"): "admin_only",
    ("POST", "/api/users/{uid}/sign-in"): "admin_only",
    # Begins a confirmation of the caller's own identity; references no network element.
    ("POST", "/api/me/sso/confirm"): "unscoped",
    # How the caller's own confirmation ended: another session's is a 404 for every role.
    ("POST", "/api/me/sso/flow"): "unscoped",
    ("GET", "/api/sso"): "admin_only",
    ("POST", "/api/sso"): "admin_only",
    ("POST", "/api/sso/test"): "admin_only",
    ("POST", "/api/sso/scim-token"): "admin_only",
    ("DELETE", "/api/sso/scim-token"): "admin_only",
}

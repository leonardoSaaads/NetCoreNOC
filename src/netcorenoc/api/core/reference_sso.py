"""The API reference's entries for single sign-on and SCIM (ADRs #570-#574), kept beside
`reference.py` at the 400-line guard and folded into its one table there: a group, a sentence.
"""

from __future__ import annotations

ACCOUNT, ADMIN, SETTINGS = "Account", "People", "Settings"
PUBLIC = "Sign-in and recovery"
SCIM = "Provisioning (SCIM 2.0)"

SSO_REFERENCE: dict[tuple[str, str], tuple[str, str]] = {
    ("POST", "/api/login/sso"): (PUBLIC, "Begin signing in through the identity provider"),
    ("GET", "/api/login/sso/callback"): (PUBLIC, "Where the provider sends the browser back"),
    ("POST", "/api/login/sso/logout"): (PUBLIC, "The provider's back-channel logout"),
    ("POST", "/api/me/sso/confirm"): (ACCOUNT, "Confirm who you are at the identity provider"),
    ("POST", "/api/me/sso/flow"): (ACCOUNT, "How a confirmation or a test at the provider stands"),
    ("POST", "/api/users/{uid}/sign-in"): (
        ADMIN,
        "Move an account to single sign-on, or back (step-up)",
    ),
    ("GET", "/api/sso"): (SETTINGS, "Single sign-on: the provider, its groups, provisioning"),
    ("POST", "/api/sso"): (SETTINGS, "Change single sign-on (step-up, and a passed test)"),
    ("POST", "/api/sso/test"): (SETTINGS, "Begin a test sign-in with a draft configuration"),
    ("POST", "/api/sso/scim-token"): (SETTINGS, "A new provisioning token, shown once (step-up)"),
    ("DELETE", "/api/sso/scim-token"): (SETTINGS, "Stop provisioning: remove its token"),
    ("GET", "/api/scim/v2/ServiceProviderConfig"): (SCIM, "What this SCIM service supports"),
    ("GET", "/api/scim/v2/ResourceTypes"): (SCIM, "The kinds of resource: users and groups"),
    ("GET", "/api/scim/v2/Schemas"): (SCIM, "The attributes kept of each"),
    ("GET", "/api/scim/v2/Users"): (SCIM, "Find users the provider pushed"),
    ("POST", "/api/scim/v2/Users"): (SCIM, "Create a user"),
    ("GET", "/api/scim/v2/Users/{uid}"): (SCIM, "One user"),
    ("PUT", "/api/scim/v2/Users/{uid}"): (SCIM, "Replace a user"),
    ("PATCH", "/api/scim/v2/Users/{uid}"): (SCIM, "Change a user"),
    ("DELETE", "/api/scim/v2/Users/{uid}"): (SCIM, "Delete a user"),
    ("GET", "/api/scim/v2/Groups"): (SCIM, "Find groups the provider pushed"),
    ("POST", "/api/scim/v2/Groups"): (SCIM, "Create a group"),
    ("GET", "/api/scim/v2/Groups/{gid}"): (SCIM, "One group"),
    ("PUT", "/api/scim/v2/Groups/{gid}"): (SCIM, "Replace a group"),
    ("PATCH", "/api/scim/v2/Groups/{gid}"): (SCIM, "Change a group, or its members"),
    ("DELETE", "/api/scim/v2/Groups/{gid}"): (SCIM, "Delete a group"),
}

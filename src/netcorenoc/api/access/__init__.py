"""Who may sign in and what each person and program may do: sign-in and its second step, password
recovery, single sign-on and provisioning, accounts, profiles, service tokens, roles and scope,
and the audit log.

Its route modules are imported here, so `app.py` registers each as `<package>.<module>`, and
the line that registers a route module also says which domain it belongs to.
"""

from netcorenoc.api.access import (
    admin,
    audit,
    auth,
    governance,
    people,
    recovery,
    scim,
    sign_in_way,
    sso,
    two_factor,
    users,
)

__all__ = [
    "admin",
    "audit",
    "auth",
    "governance",
    "people",
    "recovery",
    "scim",
    "sign_in_way",
    "sso",
    "two_factor",
    "users",
]

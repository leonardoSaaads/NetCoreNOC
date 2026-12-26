"""The appliance's own settings: the SNMP receiver, outgoing email, a mailbox signed in with
Microsoft, the identity provider (ADR #570), and availability — its checks and the metrics an
outside monitor scrapes (ADR #540).

Its route modules are imported here, so `app.py` registers each as `<package>.<module>`, and
the line that registers a route module also says which domain it belongs to.
"""

from netcorenoc.api.settings import (
    availability,
    email,
    mail_signin,
    metrics,
    snmp,
    sso,
)

__all__ = [
    "availability",
    "email",
    "mail_signin",
    "metrics",
    "snmp",
    "sso",
]

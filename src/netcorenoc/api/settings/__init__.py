"""The appliance's own settings: the SNMP receiver, outgoing email, and a mailbox signed in with
Microsoft.

Its route modules are imported here, so `app.py` registers each as `<package>.<module>`, and
the line that registers a route module also says which domain it belongs to.
"""

from netcorenoc.api.settings import (
    email,
    mail_signin,
    snmp,
)

__all__ = [
    "email",
    "mail_signin",
    "snmp",
]

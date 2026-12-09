"""The NOC plane: the credential vault and its custody, access grants, model providers, the
overview and the executor.

Its route modules are imported here, so `app.py` registers each as `<package>.<module>`, and
the line that registers a route module also says which domain it belongs to.
"""

from netcorenoc.api.noc import (
    noc_access,
    noc_exec,
    noc_overview,
    providers,
    secrets,
)

__all__ = [
    "noc_access",
    "noc_exec",
    "noc_overview",
    "providers",
    "secrets",
]

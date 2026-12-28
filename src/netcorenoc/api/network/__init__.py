"""The network it watches: inventory, hosts, elements, activity, the trap catalogue, and
maintenance windows.

Its route modules are imported here, so `app.py` registers each as `<package>.<module>`, and
the line that registers a route module also says which domain it belongs to.
"""

from netcorenoc.api.network import (
    activity,
    cables,
    catalogue,
    elements,
    host,
    inventory,
    maintenance,
    maintenance_ops,
)

__all__ = [
    "activity",
    "cables",
    "catalogue",
    "elements",
    "host",
    "inventory",
    "maintenance",
    "maintenance_ops",
]

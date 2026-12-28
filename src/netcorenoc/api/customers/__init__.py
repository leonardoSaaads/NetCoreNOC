"""The customers' books: the customer, its documents and circuits, its email and mailbox, its
plugins, what its agents may read, and what is kept of it.

Its route modules are imported here, so `app.py` registers each as `<package>.<module>`, and
the line that registers a route module also says which domain it belongs to.
"""

from netcorenoc.api.customers import (
    agent_release,
    circuit_live,
    circuits,
    customer_brokers,
    customer_docs,
    customer_mail,
    customer_mailbox,
    customer_plugins,
    customers,
    plugin_runs,
    records,
    sla,
)

__all__ = [
    "agent_release",
    "circuit_live",
    "circuits",
    "customer_brokers",
    "customer_docs",
    "customer_mail",
    "customer_mailbox",
    "customer_plugins",
    "customers",
    "plugin_runs",
    "records",
    "sla",
]

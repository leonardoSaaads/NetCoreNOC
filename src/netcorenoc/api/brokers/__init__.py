"""The brokers, and a remote proxy's door into one.

Its route modules are imported here, so `app.py` registers each as `<package>.<module>`, and
the line that registers a route module also says which domain it belongs to.
"""

from netcorenoc.api.brokers import (
    broker_access,
    broker_admin,
    broker_gnmi,
    broker_ingest,
    broker_signals,
    broker_snmp,
    broker_syslog,
    brokers,
    lending,
)

__all__ = [
    "broker_access",
    "broker_admin",
    "broker_gnmi",
    "broker_ingest",
    "broker_signals",
    "broker_snmp",
    "broker_syslog",
    "brokers",
    "lending",
]

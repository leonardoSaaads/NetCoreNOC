"""The broker plane's situations and alarms, and what an operator does to them: read, the gestures,
proposals, related situations, labels, and the live event stream.

Its route modules are imported here, so `app.py` registers each as `<package>.<module>`, and
the line that registers a route module also says which domain it belongs to.
"""

from netcorenoc.api.situations import (
    annotate,
    events,
    lifecycle,
    operate,
    proposals,
    read,
    related,
)

__all__ = [
    "annotate",
    "events",
    "lifecycle",
    "operate",
    "proposals",
    "read",
    "related",
]

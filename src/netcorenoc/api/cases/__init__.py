"""The NOC's cases: the case, its feed, email and plugins, its agents, routines and playbooks,
mentions, and the bell.

Its route modules are imported here, so `app.py` registers each as `<package>.<module>`, and
the line that registers a route module also says which domain it belongs to.
"""

from netcorenoc.api.cases import (
    attention,
    case_agents,
    case_email,
    case_feed,
    case_plugins,
    cases,
    playbooks,
    routine_tools,
)

__all__ = [
    "attention",
    "case_agents",
    "case_email",
    "case_feed",
    "case_plugins",
    "cases",
    "playbooks",
    "routine_tools",
]

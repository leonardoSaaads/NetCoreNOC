"""The NOC's agents: hiring and settings, the in-process runtime and its adapters, the tool
catalogue, and the MCP server.

Its route modules are imported here, so `app.py` registers each as `<package>.<module>`, and
the line that registers a route module also says which domain it belongs to.
"""

from netcorenoc.api.agents import (
    agents,
    mcp_endpoint,
)

__all__ = [
    "agents",
    "mcp_endpoint",
]

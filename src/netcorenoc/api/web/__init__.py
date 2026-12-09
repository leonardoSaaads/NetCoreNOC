"""The public surface: the console's files and stylesheets, the health probes, the API schema and
the proxy's downloads.

Its route modules are imported here, so `app.py` registers each as `<package>.<module>`, and
the line that registers a route module also says which domain it belongs to.
"""

from netcorenoc.api.web import (
    apidoc,
    proxy_download,
    static,
)

__all__ = [
    "apidoc",
    "proxy_download",
    "static",
]

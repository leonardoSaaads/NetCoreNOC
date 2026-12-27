"""A customer's plugins (ADRs #579-#584): the capability each route requires and its scope posture.

Beside `noc_map.py`, which is at the 400-line guard; `route_map.py` folds both into the one
authorization map. **Every route names the customer**, and a customer outside the caller's scope is
the 404 of one that does not exist, so nobody reaches another customer's plugins by their number.

`plugins.trust` is an admin's, and not one of `ESTATE_ADMIN`: an admin limited to a customer is
exactly who answers "Do you trust this plugin?" for it. Which plugins an editor may change, and who
may let one reach a private address, are the handlers' (`api/customers/plugin_desk.py`).
"""

from __future__ import annotations

from typing import Literal

__all__ = ["PLUGIN_ROUTE_PERMISSIONS", "PLUGIN_ROUTE_SCOPE"]

_ALL = "/api/noc/customers/{customer_id}/plugins"
_ONE = f"{_ALL}/{{plugin_id}}"

PLUGIN_ROUTE_PERMISSIONS: dict[tuple[str, str], str] = {
    ("GET", _ALL): "plugins.read",
    ("POST", _ALL): "plugins.write",
    ("POST", f"{_ALL}/check"): "plugins.write",
    ("GET", _ONE): "plugins.read",
    ("POST", _ONE): "plugins.write",
    ("POST", f"{_ONE}/find"): "plugins.write",
    ("POST", f"{_ONE}/look"): "plugins.write",
    ("POST", f"{_ONE}/try"): "plugins.write",
    ("POST", f"{_ONE}/trust"): "plugins.trust",
    ("POST", f"{_ONE}/switch"): "plugins.write",
    ("POST", f"{_ONE}/remove"): "plugins.write",
    ("POST", f"{_ONE}/again"): "plugins.write",
    # What a case's own customer has released to whoever works it: an agent, or a person.
    ("GET", "/api/noc/cases/{sid}/plugins"): "cases.work",
    ("POST", "/api/noc/cases/{sid}/plugins"): "cases.work",
    ("POST", "/api/noc/cases/{sid}/tickets"): "cases.work",
}

PLUGIN_ROUTE_SCOPE: dict[tuple[str, str], Literal["scoped", "unscoped", "admin_only"]] = {
    route: "admin_only" if capability == "plugins.trust" else "scoped"
    for route, capability in PLUGIN_ROUTE_PERMISSIONS.items()
}

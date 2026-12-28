"""What is kept of a customer (ADR #611): the capability each route requires, and its scope.

Beside `plugin_map.py`, and for the same reason: every route names the customer, and one outside
the caller's scope is the 404 of one that does not exist. `records.manage` is an admin's and not
one of `ESTATE_ADMIN`: the customer's own admin answers for how long its cases are kept, and reads
its part of the audit log without ever holding `audit.read`, which is the whole appliance's. The
posture says who may hold the capability; whose customer it is, each handler asks first.
"""

from __future__ import annotations

from typing import Literal

__all__ = ["RECORDS_ROUTE_PERMISSIONS", "RECORDS_ROUTE_SCOPE"]

_ONE = "/api/noc/customers/{customer_id}"

RECORDS_ROUTE_PERMISSIONS: dict[tuple[str, str], str] = {
    ("GET", f"{_ONE}/records"): "records.manage",
    ("POST", f"{_ONE}/records"): "records.manage",
    ("GET", f"{_ONE}/audit"): "records.manage",
    ("GET", f"{_ONE}/audit/export"): "records.manage",
}

RECORDS_ROUTE_SCOPE: dict[tuple[str, str], Literal["scoped", "unscoped", "admin_only"]] = (
    dict.fromkeys(RECORDS_ROUTE_PERMISSIONS, "admin_only")
)

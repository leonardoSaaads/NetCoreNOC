"""The brokers' routes (ADR #494): which capability each requires, and its scope posture.

Split from :mod:`netcorenoc.crosscutting.rbac.route_map` at the 400-line guard, as `noc_map.py`
and `account_map.py` were. Nothing here decides anything: `route_map.py` merges these tables into
the one authorization map, and the same tests read them there.

The proxy's door, `POST /api/brokers/ingest`, and the gNMI collector's, `GET
/api/brokers/gnmi/targets`, are not here: no person or account calls them, so they are in
`route_map.PUBLIC_ROUTES`, authenticated by the broker's own token in the handler.
"""

from __future__ import annotations

from typing import Literal

__all__ = ["BROKER_ROUTE_PERMISSIONS", "BROKER_ROUTE_SCOPE"]

# Every role reads the brokers it can see — the sidebar names them; only an admin adds, changes or
# removes one, issues a proxy's token or moves an element: a broker's rows feed the visibility
# selector `broker:<id>`, and F35 keeps every input of the scope resolver admin-written.
BROKER_ROUTE_PERMISSIONS: dict[tuple[str, str], str] = {
    ("GET", "/api/brokers"): "brokers.read",
    ("GET", "/api/brokers/{broker_id}"): "brokers.read",
    ("POST", "/api/brokers"): "brokers.write",
    ("POST", "/api/brokers/{broker_id}"): "brokers.write",
    ("POST", "/api/brokers/{broker_id}/token"): "brokers.write",
    ("POST", "/api/brokers/{broker_id}/delete"): "brokers.write",
    ("POST", "/api/elements/{ne_id}/broker"): "brokers.write",
    # ADR #525: a broker's own SNMP policy — `/api/snmp`'s two capabilities, for the same reason.
    ("GET", "/api/brokers/{broker_id}/snmp"): "config.read",
    ("POST", "/api/brokers/{broker_id}/snmp"): "config.write",
    ("POST", "/api/brokers/{broker_id}/snmp/follow"): "config.write",
    # ADR #540: a broker's availability — its silence alert and the appliance's checks beside it.
    ("GET", "/api/brokers/{broker_id}/availability"): "config.read",
    ("POST", "/api/brokers/{broker_id}/availability"): "config.write",
    # ADRs #605, #606: what a broker listens to besides traps, and whether one element's silence
    # is an alarm. Switching that off can hide an outage, so it is not an operator's.
    ("GET", "/api/brokers/{broker_id}/signals"): "config.read",
    ("POST", "/api/brokers/{broker_id}/signals"): "config.write",
    ("POST", "/api/elements/{ne_id}/watch"): "config.write",
    # ADR #608: a cable written by hand. A customer's impact is read from the cables.
    ("POST", "/api/elements/{ne_id}/cables"): "config.write",
    ("DELETE", "/api/elements/{ne_id}/cables/{cable_id}"): "config.write",
    # ADRs #612, #613: what a broker reads its devices with, whether its customer's NOC may read
    # through it, and its gNMI collector's token: a credential's rows, so an admin's.
    ("GET", "/api/brokers/{broker_id}/access"): "config.read",
    ("POST", "/api/brokers/{broker_id}/access"): "config.write",
    ("POST", "/api/brokers/{broker_id}/access/{access_id}"): "config.write",
    ("POST", "/api/brokers/{broker_id}/access/{access_id}/delete"): "config.write",
    ("POST", "/api/brokers/{broker_id}/access/{access_id}/test"): "config.write",
    ("POST", "/api/brokers/{broker_id}/share"): "config.write",
    ("POST", "/api/brokers/{broker_id}/collector"): "config.write",
    # ADR #606: the lines a broker's devices wrote, and which message of them is an alarm.
    ("GET", "/api/brokers/{broker_id}/syslog"): "config.read",
    ("POST", "/api/brokers/{broker_id}/syslog/try"): "config.read",
    ("POST", "/api/brokers/{broker_id}/syslog/messages"): "config.write",
    ("DELETE", "/api/brokers/{broker_id}/syslog/messages/{message_id}"): "config.write",
    ("GET", "/api/elements/{ne_id}/syslog"): "syslog.read",
    ("GET", "/api/situations/{sid}/syslog"): "syslog.read",
}

BROKER_ROUTE_SCOPE: dict[tuple[str, str], Literal["scoped", "unscoped", "admin_only"]] = {
    # The list and one broker answer what this principal can see: a person limited to some brokers
    # (`broker:<id>`) is shown those, counted over their own elements (F32); a broker none of whose
    # elements they see is the 404 of one that does not exist (DECISIONS #60).
    ("GET", "/api/brokers"): "scoped",
    ("GET", "/api/brokers/{broker_id}"): "scoped",
    ("POST", "/api/brokers"): "admin_only",
    ("POST", "/api/brokers/{broker_id}"): "admin_only",
    ("POST", "/api/brokers/{broker_id}/token"): "admin_only",
    ("POST", "/api/brokers/{broker_id}/delete"): "admin_only",
    ("POST", "/api/elements/{ne_id}/broker"): "admin_only",
    # ADR #525: what a network's equipment may send is the appliance's to decide, as `/api/snmp`.
    ("GET", "/api/brokers/{broker_id}/snmp"): "admin_only",
    ("POST", "/api/brokers/{broker_id}/snmp"): "admin_only",
    ("POST", "/api/brokers/{broker_id}/snmp/follow"): "admin_only",
    ("GET", "/api/brokers/{broker_id}/availability"): "admin_only",
    ("POST", "/api/brokers/{broker_id}/availability"): "admin_only",
    ("GET", "/api/brokers/{broker_id}/signals"): "admin_only",
    ("POST", "/api/brokers/{broker_id}/signals"): "admin_only",
    ("POST", "/api/elements/{ne_id}/watch"): "admin_only",
    ("POST", "/api/elements/{ne_id}/cables"): "admin_only",
    ("DELETE", "/api/elements/{ne_id}/cables/{cable_id}"): "admin_only",
    ("GET", "/api/brokers/{broker_id}/access"): "admin_only",
    ("POST", "/api/brokers/{broker_id}/access"): "admin_only",
    ("POST", "/api/brokers/{broker_id}/access/{access_id}"): "admin_only",
    ("POST", "/api/brokers/{broker_id}/access/{access_id}/delete"): "admin_only",
    ("POST", "/api/brokers/{broker_id}/access/{access_id}/test"): "admin_only",
    ("POST", "/api/brokers/{broker_id}/share"): "admin_only",
    ("POST", "/api/brokers/{broker_id}/collector"): "admin_only",
    ("GET", "/api/brokers/{broker_id}/syslog"): "admin_only",
    ("POST", "/api/brokers/{broker_id}/syslog/try"): "admin_only",
    ("POST", "/api/brokers/{broker_id}/syslog/messages"): "admin_only",
    ("DELETE", "/api/brokers/{broker_id}/syslog/messages/{message_id}"): "admin_only",
    ("GET", "/api/elements/{ne_id}/syslog"): "scoped",
    ("GET", "/api/situations/{sid}/syslog"): "scoped",
}

assert set(BROKER_ROUTE_SCOPE) == set(BROKER_ROUTE_PERMISSIONS), "the two broker tables must agree"

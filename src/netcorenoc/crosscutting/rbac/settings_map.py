"""The appliance's settings: the capability each route requires and its scope posture.

Split from `route_map.py` at the 400-line guard when Microsoft sign-in for a mailbox added two
routes (ADR #510), on the seam the table already had: everything here configures the appliance
itself — the SNMP policy (#444), the mailbox it sends from (#445), a Microsoft sign-in for a mailbox
(#510), the API reference and the schema (ADR #535), the systems it tells (#579) — and names no
network element. `route_map.py` folds both tables into `ROUTE_PERMISSIONS` and `ROUTE_SCOPE`, which
stay the one authority; nothing reads these two names but it.

Every `"unscoped"` scope entry carries its reason on the line above it, because
`tests/api/core/test_declaration.py` reads them.
"""

from __future__ import annotations

from typing import Literal

SETTINGS_ROUTE_PERMISSIONS: dict[tuple[str, str], str] = {
    # v0.30.0: the SNMP policy (#444), the SMTP server (#445) and the API reference, settings.
    ("GET", "/api/reference"): "tokens.manage",
    # ADR #535: the schema itself, for code generators — anyone signed in, person or token.
    ("GET", "/api/openapi.json"): "self.read",
    ("GET", "/api/snmp"): "config.read",
    ("POST", "/api/snmp"): "config.write",
    ("GET", "/api/email"): "config.read",
    ("POST", "/api/email"): "config.write",
    ("POST", "/api/email/test"): "config.write",
    # ADR #510: a mailbox signed in with Microsoft — whoever may set one up (checked in the handler:
    # the appliance's settings, or a vault custodian for a customer's).
    ("POST", "/api/mail/oauth/start"): "secrets.write",
    ("POST", "/api/mail/oauth/poll"): "secrets.write",
    # ADR #540: availability — its checks and thresholds, the backup records, the metrics.
    ("GET", "/api/availability"): "config.read",
    ("POST", "/api/availability/thresholds"): "config.write",
    ("POST", "/api/availability/records"): "config.write",
    ("POST", "/api/availability/handover"): "config.write",  # ADR #542, after a step-up
    ("POST", "/api/availability/resources"): "config.write",  # ADR #542, after a step-up
    ("POST", "/api/availability/act"): "config.write",  # ADR #556: back up, rehearse a restore
    ("GET", "/api/metrics"): "stats.read",
    # ADR #579: the systems the NOC tells about its cases, each with its token.
    ("GET", "/api/noc/integrations"): "config.read",
    ("POST", "/api/noc/integrations"): "config.write",
    ("POST", "/api/noc/integrations/find"): "config.write",
    ("POST", "/api/noc/integrations/{integration_id}"): "config.write",
    ("POST", "/api/noc/integrations/{integration_id}/enabled"): "config.write",
    ("POST", "/api/noc/integrations/{integration_id}/delete"): "config.write",
    ("POST", "/api/noc/integrations/{integration_id}/test"): "config.write",
    ("GET", "/api/noc/integrations/{integration_id}/deliveries"): "config.read",
    (
        "POST",
        "/api/noc/integrations/{integration_id}/deliveries/{delivery_id}/again",
    ): "config.write",
}

SETTINGS_ROUTE_SCOPE: dict[tuple[str, str], Literal["scoped", "unscoped", "admin_only"]] = {
    ("GET", "/api/reference"): "admin_only",
    # ADR #535: the OpenAPI schema — the routes' shapes, the same for every caller; it names no
    # network element.
    ("GET", "/api/openapi.json"): "unscoped",
    ("GET", "/api/snmp"): "admin_only",
    ("POST", "/api/snmp"): "admin_only",
    ("GET", "/api/email"): "admin_only",
    ("POST", "/api/email"): "admin_only",
    ("POST", "/api/email/test"): "admin_only",
    # ADR #510: a Microsoft sign-in for a mailbox — an account at Microsoft, held for the person
    # who started it (`signin_flows`); it names no network element and stores nothing.
    ("POST", "/api/mail/oauth/start"): "unscoped",
    # ADR #510: the same sign-in, asked whether it was approved — the caller's own, or a 404.
    ("POST", "/api/mail/oauth/poll"): "unscoped",
    ("GET", "/api/availability"): "admin_only",
    ("POST", "/api/availability/thresholds"): "admin_only",
    ("POST", "/api/availability/records"): "admin_only",
    ("POST", "/api/availability/handover"): "admin_only",
    ("POST", "/api/availability/resources"): "admin_only",
    ("POST", "/api/availability/act"): "admin_only",
    # ADR #540: the appliance's totals over every broker — a scoped principal gets the version
    # alone, never numbers that are not its own.
    ("GET", "/api/metrics"): "scoped",
    ("GET", "/api/noc/integrations"): "admin_only",
    ("POST", "/api/noc/integrations"): "admin_only",
    ("POST", "/api/noc/integrations/find"): "admin_only",
    ("POST", "/api/noc/integrations/{integration_id}"): "admin_only",
    ("POST", "/api/noc/integrations/{integration_id}/enabled"): "admin_only",
    ("POST", "/api/noc/integrations/{integration_id}/delete"): "admin_only",
    ("POST", "/api/noc/integrations/{integration_id}/test"): "admin_only",
    ("GET", "/api/noc/integrations/{integration_id}/deliveries"): "admin_only",
    ("POST", "/api/noc/integrations/{integration_id}/deliveries/{delivery_id}/again"): "admin_only",
}

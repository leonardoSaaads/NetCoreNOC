"""The API reference's entries for the integrations (ADR #579), kept beside `reference.py` at the
400-line guard and folded into its one table there: a group, a sentence.
"""

from __future__ import annotations

GROUP = "NOC — Integrations"
_BASE = "/api/noc/integrations"

INTEGRATIONS_REFERENCE: dict[tuple[str, str], tuple[str, str]] = {
    ("GET", _BASE): (
        GROUP,
        "The systems the NOC tells, how each is doing, and the kinds there are",
    ),
    ("POST", _BASE): (GROUP, "Add one, once it has taken a test message"),
    ("POST", f"{_BASE}/find"): (GROUP, "Where it could write: the chats a bot is in"),
    ("POST", f"{_BASE}/{{integration_id}}"): (GROUP, "Change one; a new address is tried first"),
    ("POST", f"{_BASE}/{{integration_id}}/enabled"): (GROUP, "Switch one on or off"),
    ("POST", f"{_BASE}/{{integration_id}}/delete"): (GROUP, "Remove one and its history"),
    ("POST", f"{_BASE}/{{integration_id}}/test"): (GROUP, "Send it a test message now"),
    ("GET", f"{_BASE}/{{integration_id}}/deliveries"): (GROUP, "Its last notices and their fate"),
    ("POST", f"{_BASE}/{{integration_id}}/deliveries/{{delivery_id}}/again"): (
        GROUP,
        "Send a notice that failed again",
    ),
}

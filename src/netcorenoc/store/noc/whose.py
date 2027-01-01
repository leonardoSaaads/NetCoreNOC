"""Whose a case is, and which device a credential is for, asked one way everywhere (ADR #586).

A case is the customers' who own the elements in it, whatever broker heard them: an element is its
broker's customer's until somebody says otherwise. The heading, the queue, the agents that may work
it, who may be mentioned on it, its plugins and its tickets all read these two expressions, so none
of them can answer for a different customer than another. Constants, no query of its own.
"""

from __future__ import annotations

__all__ = ["COVERS", "CUSTOMERS", "IN_SCOPE", "NAMES", "WHOSE"]

_OWNERS = (
    "SELECT COALESCE(wn.organization_id, wb.organization_id) AS customer FROM situation_alarm wa "
    "JOIN alarm al ON al.id = wa.alarm_id JOIN ne wn ON wn.id = al.ne_id "
    "JOIN broker wb ON wb.id = wn.broker_id WHERE wa.situation_id = {case}"
)
#: Every customer with an element in the case ``{case}``: an array, by number.
CUSTOMERS = f"ARRAY(SELECT DISTINCT w.customer FROM ({_OWNERS}) w ORDER BY 1)"  # nosec B608
#: The one customer of the case ``{case}``; NULL when a second one has an element in it.
WHOSE = (
    "(SELECT CASE WHEN min(w.customer) = max(w.customer) THEN min(w.customer) END "  # nosec B608
    f"FROM ({_OWNERS}) w)"
)
#: What the situation ``s`` is called from, as `called_by_root` reads it (ADR #622).
NAMES = "COALESCE(s.operator_name, s.model_name) AS given_name, s.derived_name, s.root_alarm_id"
#: Whether the case ``c`` holds an element that a limited reader sees: their numbers, an array.
IN_SCOPE = (
    "EXISTS (SELECT 1 FROM situation_alarm sa JOIN alarm a ON a.id = sa.alarm_id "
    "WHERE sa.situation_id = c.situation_id AND a.ne_id = ANY(?))"
)
#: Whether the credential ``s`` is for the device at ``{ip}`` (an inet; NULL when all that is known
#: is a name), called ``{name}``. An SNMP credential may be a whole network's (ADR #608).
COVERS = (
    "CASE WHEN s.host LIKE '%/%' THEN COALESCE({ip} <<= s.host::cidr, false) "
    "ELSE s.host = {name} END"
)

"""The API reference's entries for a customer's circuits (ADR #473), the service level kept of
them (ADR #587) and what is kept of the customer (ADR #611), beside `reference.py` at the 400-line
guard and folded into its one table there: a group, a sentence.
"""

from __future__ import annotations

GROUP = "NOC — Customers"
_ONE = "/api/noc/customers/{customer_id}"
_CIRCUIT = f"{_ONE}/circuits/{{circuit_id}}"
_OUTAGE = f"{_ONE}/outages/{{outage_id}}"

CIRCUIT_REFERENCE: dict[tuple[str, str], tuple[str, str]] = {
    ("GET", "/api/noc/circuits"): (GROUP, "Find circuits across customers by port, ODF, site"),
    ("GET", "/api/noc/circuits/state"): (GROUP, "How many of each customer's circuits are down"),
    ("GET", f"{_CIRCUIT}/live"): (GROUP, "How a circuit is now, port by port, and why"),
    ("GET", f"{_CIRCUIT}/ports/{{port_id}}"): (GROUP, "A port's traffic, errors and light, a week"),
    ("GET", f"{_ONE}/brokers"): (GROUP, "Its brokers, and whether the NOC reads through them"),
    ("POST", f"{_ONE}/brokers/{{broker_id}}"): (
        GROUP,
        "Read its devices through a broker, or stop",
    ),
    ("GET", f"{_ONE}/circuits"): (GROUP, "A customer's circuits, searched"),
    ("POST", f"{_ONE}/circuits/import"): (GROUP, "Read or store a sheet of circuits"),
    ("POST", f"{_ONE}/circuits"): (GROUP, "Add a circuit and its path"),
    ("GET", _CIRCUIT): (GROUP, "One circuit, its path hop by hop"),
    ("POST", _CIRCUIT): (GROUP, "Replace a circuit, whole"),
    ("POST", f"{_CIRCUIT}/notes"): (GROUP, "Add to a circuit's notes"),
    ("POST", f"{_CIRCUIT}/delete"): (GROUP, "Remove a circuit"),
    ("GET", f"{_ONE}/sla"): (GROUP, "A month of its service level: outages, availability, goals"),
    ("POST", f"{_ONE}/sla"): (GROUP, "Turn its service level on or off, and say what it asks"),
    ("POST", f"{_ONE}/outages"): (GROUP, "Record that a circuit was down, on a case or by hand"),
    ("POST", _OUTAGE): (GROUP, "Correct an outage: its times, and how much of it counts"),
    ("POST", f"{_OUTAGE}/delete"): (GROUP, "Remove an outage recorded by mistake"),
    ("GET", f"{_ONE}/records"): (GROUP, "How long its closed cases are kept"),
    ("POST", f"{_ONE}/records"): (GROUP, "Say how long its closed cases are kept"),
    ("GET", f"{_ONE}/audit"): (GROUP, "The audit rows about it"),
    ("GET", f"{_ONE}/audit/export"): (GROUP, "Its audit rows as NDJSON, each with its hash"),
}

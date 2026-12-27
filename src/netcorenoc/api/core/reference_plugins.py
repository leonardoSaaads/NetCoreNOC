"""The API reference's entries for a customer's plugins (ADR #579), kept beside `reference.py` at
the 400-line guard and folded into its one table there: a group, a sentence.
"""

from __future__ import annotations

GROUP = "NOC — Plugins"
_ALL = "/api/noc/customers/{customer_id}/plugins"
_ONE = f"{_ALL}/{{plugin_id}}"

PLUGIN_REFERENCE: dict[tuple[str, str], tuple[str, str]] = {
    ("GET", _ALL): (GROUP, "A customer's plugins, how each is doing, and the ones to choose from"),
    ("POST", _ALL): (GROUP, "Add a plugin: one shipped with NetCoreNOC, or a document (a draft)"),
    ("POST", f"{_ALL}/check"): (GROUP, "Check a document without storing it"),
    ("GET", _ONE): (GROUP, "One plugin: its document, settings, permissions and last deliveries"),
    ("POST", _ONE): (GROUP, "Change its document or settings"),
    ("POST", f"{_ONE}/find"): (GROUP, "What one of its fields accepts: the chats a bot is in"),
    ("POST", f"{_ONE}/look"): (GROUP, "What trusting it now would allow, its MCP tools included"),
    ("POST", f"{_ONE}/try"): (GROUP, "Run its test now"),
    ("POST", f"{_ONE}/trust"): (GROUP, "Trust exactly what it says now, and switch it on"),
    ("POST", f"{_ONE}/switch"): (GROUP, "Switch it off, or on again"),
    ("POST", f"{_ONE}/remove"): (GROUP, "Remove it, with its secrets and its history"),
    ("POST", f"{_ONE}/again"): (GROUP, "Try again something it could not deliver"),
    ("GET", "/api/noc/cases/{sid}/plugins"): (GROUP, "What a case's customer's plugins can do"),
    ("POST", "/api/noc/cases/{sid}/plugins"): (GROUP, "Use one of them on the case"),
    ("POST", "/api/noc/cases/{sid}/tickets"): (GROUP, "Open the case's ticket, or link one"),
}

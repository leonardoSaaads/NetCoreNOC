"""The API reference of the brokers and what they hear (ADRs #494, #605, #606, #608), beside
`reference.py` at the 400-line guard and folded into its one table there: a group, a sentence.
"""

from __future__ import annotations

GROUP = "Brokers"

BROKER_REFERENCE: dict[tuple[str, str], tuple[str, str]] = {
    ("GET", "/api/brokers"): (GROUP, "List the brokers (monitored networks) you can see"),
    ("GET", "/api/brokers/{broker_id}"): (GROUP, "One broker and how its traps arrive"),
    ("POST", "/api/brokers"): (GROUP, "Add a broker: own port, remote proxy or ranges"),
    ("POST", "/api/brokers/{broker_id}"): (GROUP, "Change a broker or switch it off"),
    ("POST", "/api/brokers/{broker_id}/token"): (GROUP, "Issue a new proxy token (once)"),
    ("POST", "/api/brokers/{broker_id}/delete"): (
        GROUP,
        "Remove a broker that received nothing (step-up)",
    ),
    ("GET", "/api/brokers/{broker_id}/snmp"): (GROUP, "A broker's SNMP policy, or the default"),
    ("POST", "/api/brokers/{broker_id}/snmp"): (GROUP, "Give a broker its own SNMP policy"),
    ("POST", "/api/brokers/{broker_id}/snmp/follow"): (
        GROUP,
        "A broker follows the default SNMP policy again",
    ),
    ("GET", "/api/brokers/{broker_id}/availability"): (
        GROUP,
        "A broker's intake, silence alert and the appliance's checks",
    ),
    ("POST", "/api/brokers/{broker_id}/availability"): (
        GROUP,
        "Set when a broker's silence raises a warning",
    ),
    ("GET", "/api/brokers/{broker_id}/signals"): (
        GROUP,
        "What a broker hears besides traps: who answers, and syslog",
    ),
    ("POST", "/api/brokers/{broker_id}/signals"): (
        GROUP,
        "Set how a broker's elements are asked, and what it takes of syslog",
    ),
    ("POST", "/api/elements/{ne_id}/watch"): (GROUP, "Whether an element's silence is an alarm"),
    ("POST", "/api/elements/{ne_id}/cables"): (
        GROUP,
        "Write a cable between two elements of one customer",
    ),
    ("DELETE", "/api/elements/{ne_id}/cables/{cable_id}"): (GROUP, "Remove a cable by hand"),
    ("GET", "/api/brokers/{broker_id}/syslog"): (
        GROUP,
        "A broker's syslog lines that are no alarm, and its messages",
    ),
    ("POST", "/api/brokers/{broker_id}/syslog/try"): (
        GROUP,
        "Try a message on the lines kept; nothing is saved",
    ),
    ("POST", "/api/brokers/{broker_id}/syslog/messages"): (
        GROUP,
        "Make a syslog message an alarm, or change one",
    ),
    ("DELETE", "/api/brokers/{broker_id}/syslog/messages/{message_id}"): (
        GROUP,
        "Remove a broker's syslog message",
    ),
    ("GET", "/api/brokers/{broker_id}/access"): (GROUP, "What a broker reads its devices with"),
    ("POST", "/api/brokers/{broker_id}/access"): (GROUP, "Give a broker an SNMP or gNMI access"),
    ("POST", "/api/brokers/{broker_id}/access/{access_id}"): (GROUP, "Change a broker's access"),
    ("POST", "/api/brokers/{broker_id}/access/{access_id}/delete"): (
        GROUP,
        "Remove a broker's access",
    ),
    ("POST", "/api/brokers/{broker_id}/access/{access_id}/test"): (
        GROUP,
        "Read a few devices with a broker's access",
    ),
    ("POST", "/api/brokers/{broker_id}/share"): (
        GROUP,
        "Let the customer's NOC read through a broker",
    ),
    ("POST", "/api/brokers/{broker_id}/collector"): (GROUP, "The token of a gNMI collector"),
    ("GET", "/api/brokers/gnmi/targets"): (GROUP, "The devices a gNMI collector subscribes to"),
    ("GET", "/api/elements/{ne_id}/syslog"): (GROUP, "What an element logged that is no alarm"),
    ("GET", "/api/noc/cases/{sid}/log"): (
        "NOC — Cases",
        "What a case's devices wrote to syslog around its alarms",
    ),
    ("GET", "/api/noc/cases/{sid}/impact"): (
        "NOC — Cases",
        "The circuits a case's faults reach, and whose they are",
    ),
    ("GET", "/api/situations/{sid}/syslog"): (
        GROUP,
        "What a situation's elements logged around it",
    ),
    ("POST", "/api/elements/{ne_id}/broker"): (GROUP, "Move an element to another broker"),
    ("POST", "/api/brokers/ingest"): (GROUP, "A remote proxy's batch of traps"),
}

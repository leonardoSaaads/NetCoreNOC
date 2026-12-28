"""The routines the guide shows, each one that works (ADRs #533, #594, #595).

The owner's own — a Zayo circuit on XCVR 32 —, a ping before SSH, two devices compared, a routine
built from another, the two an optical network asks for first — is this channel within its limits,
and where does this fibre end — and a device's log and configuration brought to the case. An agent
reads them before it writes one, and the console offers them as a start. The tests validate them
all.

Pure.
"""

from __future__ import annotations

from typing import Any

__all__ = ["EXAMPLES"]

#: The owner's own example (ADR #533): a Zayo circuit on a Ciena's XCVR, Jacksonville to Fargo.
ZAYO_PORT: dict[str, Any] = {
    "name": "Zayo circuit port check",
    "description": "Reads a transceiver port and says whether the circuit on it is down. "
    "Call with the device and the XCVR number.",
    "inputs": {
        "host": {"type": "host", "description": "the device", "default": "{ip}"},
        "xcvr": {"type": "number", "description": "the transceiver (XCVR) number"},
        "circuit": {
            "type": "text",
            "description": "the circuit ID",
            "default": "FBDK/249935/002/ZFS",
        },
    },
    "start": "read",
    "steps": {
        "read": {
            "do": {"ssh": {"host": "{host}", "command": "xcvrs show xcvr {xcvr}"}},
            "save": {"admin": {"after": "AdminState"}, "link": {"after": "LinkStatus"}},
            "next": [
                {"if": {"ok": False}, "go": "no_access"},
                {"if": {"value": "admin", "is": "DOWN"}, "go": "admin_down"},
                {"if": {"value": "link", "is": "DOWN"}, "go": "link_down"},
                {"if": {"value": "link", "is": "UP"}, "go": "link_up"},
                {"go": "unread"},
            ],
        },
        "link_down": {
            "end": "report",
            "result": "link_down",
            "summary": "Circuit {circuit} down: XCVR {xcvr} AdminState {admin}, LinkStatus {link}.",
            "recommend": "Contact Zayo by email (read the customer's Work Contact for Zayo).",
        },
        "admin_down": {
            "end": "report",
            "result": "admin_down",
            "summary": "XCVR {xcvr} is administratively down: someone shut it.",
            "recommend": "Ask the customer whether the shutdown was planned.",
        },
        "link_up": {
            "end": "report",
            "result": "link_up",
            "summary": "Circuit {circuit} up: XCVR {xcvr} LinkStatus {link}.",
        },
        "unread": {
            "end": "report",
            "result": "unread",
            "summary": "XCVR {xcvr} answered without a LinkStatus: read it yourself.",
        },
        "no_access": {
            "end": "report",
            "result": "no_access",
            "summary": "Could not read XCVR {xcvr} on {host}: {read.detail}.",
            "recommend": "Check the credential, or set the case pending_device_access.",
        },
    },
}

#: Ping first; SSH only when the device answers — no credential spent on a dead path.
PING_THEN_PORT: dict[str, Any] = {
    "name": "Reachability, then the port",
    "description": "Pings the device, traces the path when it does not answer, and reads the "
    "port when it does.",
    "inputs": {
        "host": {"type": "host", "description": "the device", "default": "{ip}"},
        "port": {"type": "text", "description": "the port, as the device names it"},
    },
    "start": "ping",
    "steps": {
        "ping": {
            "do": {"ping": {"host": "{host}", "count": 3}},
            "next": [{"if": {"ok": True}, "go": "port"}, {"go": "path"}],
        },
        "path": {
            "do": {"trace": {"host": "{host}"}},
            "next": [
                {"if": {"value": "path.degraded", "is": "yes"}, "go": "lost_on_the_way"},
                {"go": "unreachable"},
            ],
        },
        "port": {
            "do": {"ssh": {"host": "{host}", "command": "show interface {port}"}},
            "next": [{"if": {"contains": "down"}, "go": "port_down"}, {"go": "port_up"}],
        },
        "lost_on_the_way": {
            "end": "report",
            "result": "path_loss",
            "summary": "{host} does not answer; the path loses packets from hop "
            "{path.worst_hop_ttl} ({path.worst_hop}): {path.worst_why}.",
        },
        "unreachable": {
            "end": "report",
            "result": "unreachable",
            "summary": "{host} does not answer ping; the trace stops at {path.last_hop}.",
            "recommend": "Set the case pending_connectivity.",
        },
        "port_down": {"end": "report", "result": "port_down", "summary": "Port {port} is down."},
        "port_up": {"end": "report", "result": "port_up", "summary": "Port {port} is up."},
    },
}

#: Two devices, one answer: the optical power read at both ends of a span, compared.
COMPARE_ENDS: dict[str, Any] = {
    "name": "Compare both ends of a span",
    "description": "Reads the receive power at both ends of a link and says which side is low.",
    "inputs": {
        "a": {"type": "host", "description": "the A end", "default": "{ip}"},
        "b": {"type": "host", "description": "the B end"},
        "port": {"type": "text", "description": "the port on both ends"},
    },
    "start": "side_a",
    "steps": {
        "side_a": {
            "do": {"ssh": {"host": "{a}", "command": "show xcvr status port {port}"}},
            "save": {"rx_a": {"number_after": "Rx Power"}},
            "next": [{"go": "side_b"}],
        },
        "side_b": {
            "do": {"ssh": {"host": "{b}", "command": "show xcvr status port {port}"}},
            "save": {"rx_b": {"number_after": "Rx Power"}},
            "next": [
                {"if": {"value": "rx_a", "below_value": "rx_b", "by": 3}, "go": "a_low"},
                {"if": {"value": "rx_b", "below_value": "rx_a", "by": 3}, "go": "b_low"},
                {"go": "even"},
            ],
        },
        "a_low": {
            "end": "report",
            "result": "a_low",
            "summary": "{a} receives {rx_a} dBm, {b} {rx_b} dBm: the fault is toward {a}.",
        },
        "b_low": {
            "end": "report",
            "result": "b_low",
            "summary": "{b} receives {rx_b} dBm, {a} {rx_a} dBm: the fault is toward {b}.",
        },
        "even": {
            "end": "report",
            "result": "even",
            "summary": "Both ends receive alike ({rx_a} / {rx_b} dBm).",
        },
    },
}

#: A tree built from a tree already written: routine 12 (say, the Zayo port check) as one step.
REUSE: dict[str, Any] = {
    "name": "Zayo LOS on its own",
    "description": "Runs on a Ciena loss-of-signal alarm: checks the port through the Zayo "
    "routine, and queues the case with its answer.",
    "match": {"vendors": ["ciena"], "severities": ["critical", "major"]},
    "inputs": {"xcvr": {"type": "number", "description": "the XCVR", "default": "32"}},
    "start": "port",
    "steps": {
        "port": {
            "do": {"routine": {"id": 12, "inputs": {"host": "{ip}", "xcvr": "{xcvr}"}}},
            "next": [
                {"if": {"value": "port.result", "is": "link_down"}, "go": "carrier"},
                {"go": "look"},
            ],
        },
        "carrier": {"end": "queue", "note": "{port.summary} Next: contact Zayo by email."},
        "look": {"end": "queue", "note": "Automated checks: {port.summary}"},
    },
}

#: A coherent channel's health, as Cisco's IOS XR says it: every number with the limits it must
#: keep, which are the modem's and the design's — the caller's to change, so they are inputs.
OPTICAL_CHANNEL: dict[str, Any] = {
    "name": "Optical channel check",
    "description": "Reads a coherent port's receive power, OSNR, error rate and Q factor, puts "
    "them in the case and says whether they are within limits.",
    "inputs": {
        "host": {"type": "host", "description": "the transponder", "default": "{ip}"},
        "port": {"type": "text", "description": "the port", "default": "{port}"},
        "min_osnr": {"type": "number", "description": "lowest OSNR, dB", "default": "24"},
        "max_ber": {"type": "number", "description": "highest pre-FEC BER", "default": "0.01"},
    },
    "start": "optics",
    "steps": {
        "optics": {
            "do": {"ssh": {"host": "{host}", "command": "show controllers optics {port}"}},
            "save": {
                "rx_power": {
                    "number_after": "RX Power =",
                    "label": "Receive power",
                    "unit": "dBm",
                    "min": -22,
                    "max": 10,
                },
                "osnr": {
                    "number_after": "Optical Signal to Noise Ratio",
                    "label": "OSNR",
                    "unit": "dB",
                    "min": "min_osnr",
                },
            },
            "next": [{"if": {"ok": False}, "go": "no_access"}, {"go": "errors"}],
        },
        "errors": {
            "do": {"ssh": {"host": "{host}", "command": "show controllers coherentDSP {port}"}},
            "save": {
                "pre_fec_ber": {
                    "number_after": "PREFEC BER",
                    "label": "Pre-FEC BER",
                    "max": "max_ber",
                },
                "post_fec_ber": {
                    "number_after": "POSTFEC BER",
                    "label": "Post-FEC BER",
                    "max": 0,
                },
                "q": {"number_after": "Q-Factor", "label": "Q factor", "unit": "dB"},
            },
            "next": [{"go": "judge"}],
        },
        "judge": {
            "next": [
                {"if": {"value": "osnr", "is_set": False}, "go": "no_signal"},
                {"if": {"within": False}, "go": "outside"},
                {"go": "healthy"},
            ]
        },
        "healthy": {
            "end": "report",
            "result": "healthy",
            "summary": "Port {port} is within limits: OSNR {osnr} dB, pre-FEC BER {pre_fec_ber}.",
        },
        "outside": {
            "end": "report",
            "result": "degraded",
            "summary": "Port {port} is outside its limits: OSNR {osnr} dB, pre-FEC BER "
            "{pre_fec_ber}, receive power {rx_power} dBm.",
            "recommend": "Read the line's spans and take an OTDR trace of the one that lost power.",
        },
        "no_signal": {
            "end": "report",
            "result": "no_signal",
            "summary": "Port {port} receives no signal ({rx_power} dBm).",
            "recommend": "Take an OTDR trace of the first span of its path.",
        },
        "no_access": {
            "end": "report",
            "result": "no_access",
            "summary": "Could not read port {port} on {host}: {optics.detail}.",
        },
    },
}

#: What an engineer does through the VPN at every fibre cut: start the scan, wait for it, copy the
#: trace out, read where the fibre ends. Cisco NCS 1010; other equipment has its own two commands.
OTDR_TRACE: dict[str, Any] = {
    "name": "OTDR trace into the case",
    "description": "Measures the fibre on a line port, puts the trace in the case and says where "
    "the fibre ends.",
    "inputs": {
        "host": {"type": "host", "description": "the line system", "default": "{ip}"},
        "port": {"type": "text", "description": "the line port", "default": "{port}"},
        "span_km": {"type": "number", "description": "the span's length, km", "default": "80"},
    },
    "timeout_s": 600,
    "start": "scan",
    "steps": {
        "scan": {
            "do": {"ssh": {"host": "{host}", "command": "otdr-start controller ots {port} rx"}},
            "next": [{"if": {"ok": False}, "go": "no_scan"}, {"go": "wait"}],
        },
        "wait": {
            "do": {
                "ssh": {"host": "{host}", "command": "show controllers ots {port} otdr-info rx"}
            },
            "until": {"if": {"contains": "Data Ready"}, "every_s": 10, "for_s": 240},
            "save": {"file": {"after": "SOR file"}},
            "next": [{"if": {"value": "file", "is_set": True}, "go": "trace"}, {"go": "no_scan"}],
        },
        "trace": {
            "do": {"fetch": {"host": "{host}", "path": "{file}"}},
            "save": {
                "fibre_end": {
                    "field": "end_km",
                    "label": "Fibre ends at",
                    "unit": "km",
                    "min": "span_km",
                },
                "loss": {"field": "loss_db", "label": "Fibre loss", "unit": "dB"},
            },
            "next": [
                {"if": {"ok": False}, "go": "no_file"},
                {"if": {"value": "fibre_end", "below_value": "span_km", "by": 1}, "go": "cut"},
                {"go": "whole"},
            ],
        },
        "cut": {
            "end": "report",
            "result": "cut",
            "summary": "The fibre ends at {fibre_end} km of {span_km} km.",
            "recommend": "Send the field team to {fibre_end} km from this site.",
        },
        "whole": {
            "end": "report",
            "result": "whole",
            "summary": "The fibre is whole: {fibre_end} km, {loss} dB; its worst point loses "
            "{trace.worst_loss_db} dB at {trace.worst_km} km.",
        },
        "no_scan": {
            "end": "report",
            "result": "no_scan",
            "summary": "The scan on {port} did not finish: {scan.detail}.",
            "recommend": "Check that the port has an OTDR and no other application is using it.",
        },
        "no_file": {
            "end": "report",
            "result": "no_file",
            "summary": "The trace is on {host} and could not be brought: {trace.detail}.",
            "recommend": "Check the SFTP credential of this device.",
        },
    },
}

#: What a case needs beside its numbers: the device's log and its configuration, as files. The
#: configuration goes without its passwords and is shown beside the one kept before it.
LOG_AND_CONFIG: dict[str, Any] = {
    "name": "Log and configuration into the case",
    "description": "Puts the device's log and its configuration in the case as files, with the "
    "log's lines about the alarm's interface first.",
    "inputs": {"host": {"type": "host", "description": "the device", "default": "{ip}"}},
    "start": "log",
    "steps": {
        "log": {
            "do": {"ssh": {"host": "{host}", "command": "show logging"}},
            "keep": {"as": "{host}.log", "mark": ["{interface}", "error", "changed state"]},
            "next": [{"if": {"ok": False}, "go": "no_access"}, {"go": "config"}],
        },
        "config": {
            "do": {"ssh": {"host": "{host}", "command": "show running-config"}},
            "keep": {"as": "{host}.conf"},
            "next": [{"go": "kept"}],
        },
        "kept": {
            "end": "report",
            "result": "kept",
            "summary": "{log.lines} lines of log, {log.marked} of them worth reading, and the "
            "configuration of {host} are in the case.",
        },
        "no_access": {
            "end": "report",
            "result": "no_access",
            "summary": "Could not read {host}: {log.detail}.",
        },
    },
}

EXAMPLES: dict[str, dict[str, Any]] = {
    "zayo_port_down": ZAYO_PORT,
    "ping_then_port": PING_THEN_PORT,
    "compare_two_devices": COMPARE_ENDS,
    "reuse_a_routine": REUSE,
    "optical_channel": OPTICAL_CHANNEL,
    "otdr_trace": OTDR_TRACE,
    "log_and_config": LOG_AND_CONFIG,
}

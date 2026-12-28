"""The audit actions on what the network says and when it is listened to — part of `audit.ACTIONS`.

Split from `audit.py` at the 400-line guard, as `audit_noc.py` is: who changed what a broker hears
and signs in with, and who declared that an estate would go quiet. All answer one auditor's
question — *why did we hear nothing?* — so they are kept side by side.
"""

from __future__ import annotations

NETWORK_ACTIONS: frozenset[str] = frozenset(
    {
        # ADRs #605, #606: what a broker hears besides traps, and whether one element's silence
        # is an alarm. Either can hide an outage, so each change is a row.
        "ingest.signals",
        "ingest.watch",
        "ingest.syslog.message",  # admin: a syslog message of a broker is an alarm from now on
        "ingest.syslog.message.delete",
        # ADR #608: who is wired to whom — read from the devices (system actor), or by hand.
        "ingest.wiring.read",
        "ingest.cable.create",
        "ingest.cable.delete",
        # ADRs #612, #613: what a broker reads its devices with (never the secret itself), whether
        # its customer's NOC may read through it, and the token of its gNMI collector.
        "broker.access.create",
        "broker.access.update",
        "broker.access.delete",
        "broker.access.test",
        "broker.share",
        "broker.collector",
        # v0.21.0 — maintenance windows. **Six actions, not one carrying a verb** (DECISIONS #255):
        # an auditor asking *"who declared this estate would go quiet, and who agreed"* must not
        # read a details blob to learn which change a row records. `.create` and `.update` carry
        # `agent: true` for a service token: **an agent-created window is marked** (Part III).
        "maintenance.window.create",  # editor+ or an agent: planned work was declared
        "maintenance.window.update",  # editor+: its schedule, targets or rules changed
        "maintenance.window.confirm",  # D6: an editor or admin agreed to a window over six hours
        "maintenance.window.cancel",  # editor+: called off before it ran. A STATE, not a delete.
        "maintenance.window.extend",  # editor+: the work is running long
        # system actor: a window stopped being in force, and what its ledger surfaced (II.2). The
        # one row an operator reads to answer *"did anything break while we were not looking"*.
        "maintenance.window.end",
        # v0.21.1 — **written only as a denial.** A successful read of a window is not audited;
        # this exists because the perimeter's contract is that a scope denial is recorded under
        # the action the caller attempted, and until F153 every denial on this resource — a read,
        # a confirm, an end — was filed as an attempted `.update`. An auditor reading the log saw
        # a scoped principal probing the write surface when they had opened a card.
        "maintenance.window.read",
    }
)

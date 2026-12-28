"""The NOC plane's audit actions — part of the frozen catalog `audit.ACTIONS` (ADRs #455-#461).

Split from `audit.py` at the 400-line guard, on the seam the product has: the broker's actions
there, the NOC's here. `audit.ACTIONS` is the union and stays the one authority; nothing else reads
this name.
"""

from __future__ import annotations

NOC_ACTIONS: frozenset[str] = frozenset(
    {
        # The credential vault (ADRs #455-#458). One action per act an auditor asks about
        # separately — who created, changed, deleted or READ a credential, who let agents use it,
        # who named a custodian or an agent, and which agent leased, used or let go of one. A
        # failed step-up is the attempted act with outcome `denied`; `noc.secret.read` is written
        # only as a denial. No row ever holds a secret value or a lease.
        "noc.secret.create",
        "noc.secret.update",
        "noc.secret.delete",
        "noc.secret.reveal",
        "noc.secret.read",
        "noc.secret.agents",
        "noc.grant.change",
        "noc.broker.use",  # ADR #613: a custodian has the NOC read through a broker, or stops it
        "noc.lease.issue",
        "noc.lease.use",
        "noc.lease.revoke",
        # Cases (ADRs #459-#461): who opened (ADR #480), took, released, edited, set pending or
        # resolved a case, and
        # who posted on its feed — under the actor's name, person or agent. The case loop's own
        # moves are events in the case feed, not audit rows: nobody chose them.
        "noc.case.open",
        # ADR #611: how long a customer's closed cases are kept: who said so and what was erased;
        # and who read or took away its part of this log.
        "noc.records.keep",
        "noc.records.erase",
        "noc.records.read",
        "noc.records.export",
        # ADR #481: who changed a customer's email settings or sent it a test message.
        "noc.customer.mail",
        "noc.case.take",
        "noc.case.release",
        "noc.case.update",
        "noc.case.status",
        "noc.case.resolve",
        "noc.case.post",
        "noc.case.send_update",
        "noc.case.email",  # ADR #500: an email from a case, sent or not
        # ADR #602: a file attached, taken out, and one whose bytes left the console.
        "noc.case.file.add",
        "noc.case.file.remove",
        "noc.case.file.read",
        # The executor and playbooks (ADRs #462, #463): every act on a device — by an agent's
        # lease or by a playbook — with what kind of act, how it ended, never the command's
        # output; who stored or changed a playbook; and how each run ended.
        "noc.exec",
        "noc.playbook.create",
        "noc.playbook.update",
        "noc.playbook.run",
        # The NOC's agents (ADRs #465-#467): who hired, changed, woke, paused, resumed or
        # terminated an agent, who gave it a new key, how each of its runs was reported ended, and
        # who routed or escalated a case — never an instruction's text, a key or a token.
        "noc.agent.create",
        "noc.agent.update",
        "noc.agent.invoke",
        "noc.agent.pause",
        "noc.agent.resume",
        "noc.agent.terminate",
        "noc.agent.rotate",
        "noc.run.finish",
        "noc.case.assign",
        "noc.case.escalate",
        # ADR #471: the appliance opened a credential to act for someone — an agent's AI
        # provider key for one of its runs (under the agent's token), or a custodian's model list
        # (under the custodian). Never the key itself.
        "noc.secret.use",
        # ADR #473: the customers' books — who changed a customer's instructions or the NOC's
        # memory of it, its workbook, its documents (by name and SHA-256) and its circuits, and
        # who imported a sheet of them. Never a document's content, a contact's details or a note.
        "noc.customer.update",
        "noc.customer.memory",
        "noc.customer.release",  # ADR #515: an item opened or closed to the customer's agents
        "noc.contact.create",
        "noc.contact.update",
        "noc.contact.delete",
        "noc.doc.upload",
        "noc.doc.delete",
        "noc.circuit.create",
        "noc.circuit.update",
        "noc.circuit.notes",
        "noc.circuit.delete",
        # ADR #587: what a customer's contract asks, and who recorded, corrected or removed the
        # outage of a circuit: when, and how much of it counts. Never the note.
        "noc.sla.update",
        "noc.outage.create",
        "noc.outage.update",
        "noc.outage.delete",
        "noc.circuit.import",
        # ADR #477: an admin stopped serving a customer — its book deleted, its elements back in
        # the default organization; the row names what went, by kind, and who confirmed it.
        "noc.customer.end",
        # ADR #579: a customer's plugin — who added, changed, trusted, switched, removed or tried
        # it, who asked for a delivery again, and each use of it by a routine, an agent or a
        # person. Never a secret of it, nor what was sent.
        "noc.plugin.create",
        "noc.plugin.update",
        "noc.plugin.trust",
        "noc.plugin.enable",
        "noc.plugin.disable",
        "noc.plugin.remove",
        "noc.plugin.try",
        "noc.plugin.again",
        "noc.plugin.use",
        "noc.plugin.ticket",
        "noc.plugin.inventory",
    }
)

"""What a refused attempt is called in the audit log: one catalogue action for each capability whose
refusal is recorded. A table and nothing else; the decision is `perimeter.py`'s."""

from __future__ import annotations

from netcorenoc.crosscutting import rbac

# Presentation layer for the audited-denied set: each capability in
# ``rbac.AUDITED_DENIED_PERMISSIONS`` (the single source) maps to the catalog action logged on a
# denied (403) attempt. The keys equal that set — asserted below and by
# ``tests/security/test_rbac.py::test_f8_audited_denied_single_source`` (F8).
DENIED_ACTION = {
    "quarantine.read": "quarantine.read",
    "audit.read": "audit.read",
    "audit.export": "audit.export",
    "audit.prune": "prune.manual",
    "users.manage": "user.update",
    "tokens.manage": "token.create",
    "config.read": "config.change",  # a denied config *access* is logged under the config action
    "config.write": "config.change",  # (F21, v0.6.0) below: a logic change, under its own action
    "scorer.preview": "scorer.preview",
    "scorer.write": "scorer.config.update",
    # v0.7.0 (F27): an attempted privilege change, under the policy action it tried to perform.
    "rbac.read": "rbac.policy.update",
    "rbac.write": "rbac.policy.update",
    "scope.read": "scope.policy.update",
    "scope.write": "scope.policy.update",
    "secrets.read": "noc.secret.read",
    "secrets.write": "noc.secret.update",
    "secrets.reveal": "noc.secret.reveal",
    "secrets.grants": "noc.grant.change",
    "agents.manage": "noc.agent.update",
    "records.manage": "noc.records.read",
}
# Fail fast at import if the presentation mapping drifts from the authorization source of truth.
assert set(DENIED_ACTION) == set(rbac.AUDITED_DENIED_PERMISSIONS), (
    "DENIED_ACTION keys must equal rbac.AUDITED_DENIED_PERMISSIONS (single source of truth)"
)

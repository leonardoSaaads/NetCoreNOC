"""Tamper-evident audit log: canonicalization, hash chain, verify and export.

Every audit row is hash-chained: ``entry_hash = sha256(prev_hash + canonical)`` where
``canonical`` is the row's fields serialized deterministically. The genesis ``prev_hash``
is 64 zeros. The ``audit_log`` table is append-only at the storage layer (SQLite
``BEFORE UPDATE``/``BEFORE DELETE`` triggers, migration ``0002``), so any edit to history
breaks the chain and is detectable by :func:`verify_chain`.

**Keyed since ADR #453**: ``mac`` is an HMAC of ``entry_hash`` under a key the database never holds,
so a writer of the table cannot forge a valid tail; the first sealed id is anchored, sealed too.

The event catalog (frozen in ``docs/gates/v0.2-phase-1.md``) is enumerated in
:data:`ACTIONS`. Writers live at the API call sites (Phase 3 S4); this module owns the
cryptographic contract and the offline tooling.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from netcorenoc.crosscutting.auditing.audit_noc import NOC_ACTIONS
from netcorenoc.crosscutting.auditing.audit_seal import entry_mac, mac_ok, rekey_anchor
from netcorenoc.crosscutting.sealing import vault

if TYPE_CHECKING:
    from netcorenoc.store import Store

GENESIS_HASH = "0" * 64

# Fields that make up the canonical form, in the exact key set the hash commits to.
CANONICAL_KEYS = (
    "id",
    "ts",
    "actor",
    "role",
    "source_ip",
    "action",
    "object_type",
    "object_id",
    "outcome",
    "details",
)

# Frozen event catalog. Every mutating endpoint and sensitive read maps to one of these.
# Retired in v0.3.0 (§5.8): "legacy_token.used" — the shared token was removed, so no new
# rows are written, but historical rows remain valid and still verify against the hash chain.
ACTIONS: frozenset[str] = frozenset(
    {
        # auth
        "login.ok",
        "login.fail",
        "login.lockout",
        "logout",
        # ADR #574: the super admin used a password while everyone else signs in through the
        # identity provider. Its own action: the first thing to look for after an incident.
        "login.emergency",
        "password.change",
        # v0.30.0 (ADR #445): a recovery link asked for (matched or not), and a password set by one.
        "password.reset.request",
        "password.reset",
        # ADR #482: two-factor sign-in. An authenticator enrolled (at a sign-in), new recovery
        # codes, and an authenticator forgotten (by its person, or by an admin for someone else).
        "twofactor.enroll",
        "twofactor.recovery_codes",
        "twofactor.reset",
        # v0.25.0: a person's own display name or photo (ADR #401, #402). One action for both, the
        # field in `details`; an admin changing someone else's is `user.update`.
        "profile.update",
        # management
        "user.create",
        "user.update",
        "user.delete",
        "role.change",
        "token.create",
        "token.revoke",
        "config.change",
        # v0.30.0: the SNMP receiver's policy (#444), the SMTP server and a test send (#445).
        "snmp.config.change",
        "email.config.change",
        "email.test",
        # ADRs #570-#572: the identity provider — what is trusted, a test of it, the token its
        # provisioning uses, and a group it pushed. A person it changes is `user.*`, `role.change`.
        "sso.config.change",
        "sso.test",
        "sso.token",
        "sso.group",
        "availability.change",  # ADR #540: a threshold, or a broker's silence alert
        "backup.record",  # ADR #540: a backup, restore drill or key check recorded
        "backup.request",  # ADR #556: a backup or restore drill asked for from the console
        "instance.handover",  # ADR #542: the leader stopped, after a step-up, for its standby
        "instance.resize",  # ADR #542: the pods' saved size, after a step-up
        "vault.rekey",  # ADR #544: a key rotation's checkpoint (`audit_seal.REKEY_ACTION`)
        # v0.31.0 (ADR #452): a SQLite history imported into PostgreSQL by the CLI, once.
        "db.import",
        # operation
        "feedback",
        "label.set",
        # v0.16.3: withdrawing a declaration is its own action rather than a `label.set` carrying a
        # flag, for the reason the five gestures are five actions (DECISIONS #255): an auditor
        # asking *"who took the operator's severity off this alarm class"* must not have to read a
        # details blob to find out that a row recorded a removal.
        "label.clear",
        "situation.close",
        # v0.16.0 — the five operator gestures. Five actions rather than one `situation.restructure`
        # for the reason there are five routes (DECISIONS #255): an auditor asking *"who moved an
        # alarm out of this incident, and when"* must not have to read a details blob to find out
        # which kind of restructuring a row records. `alarm.clear` is named for its object, because
        # a zombie clear is a fact about an ALARM and not about a grouping.
        "situation.move",
        "situation.merge",
        "situation.split",
        "situation.name",
        "alarm.clear",
        # v0.16.5 — the batch envelope around N `alarm.clear` rows (DECISIONS #301). It does **not**
        # replace them: every alarm still writes its own `alarm.clear` carrying `bulk: true`, so the
        # question *"who cleared this alarm"* is answered by the same query it always was and does
        # not have to know that bulk exists. This row answers the different question an auditor asks
        # of a batch — *"who decided to clear a whole situation at once, and how many went"* — which
        # no per-alarm row can answer, because none of them knows it was one of twelve.
        "alarm.clear_all",
        # v0.16.2 — promotion WITHOUT judging (`PREREGISTRATION-0.16.2.md` §2.2, DECISIONS #273).
        # **This row is the whole durable record of a bare promotion**, deliberately: a reader
        # two months later tells an affirmation (a `feedback` row and a `verdict` event) from a bare
        # promotion (this, and neither), and the hash chain makes this the stronger record.
        "situation.promote",
        "prune.manual",
        # sensitive reads
        "quarantine.read",
        "audit.read",
        "audit.export",
        # v0.3.0 — the learned entity model
        "entity.promote",  # system actor: an NE subdivided into a learned entity
        "entity.reset",  # admin: reset an NE's learned entity key
        "profile.reset",  # admin: reset an NE's varbind profiler state
        "severity.confirm",  # system actor: a varbind confirmed as an NE's severity field
        "ingest.gap",  # system actor: a durable record of dropped traps
        # v0.6.0 — the scoring seam. Retuning the link formula is a system-wide logic change,
        # so it is admin-only and every apply, rollback, preview, and degradation is recorded.
        "scorer.config.update",  # admin: appended a config and/or moved the active pointer
        "scorer.preview",  # admin: ran a read-only what-if over recent alarms
        "scorer.fallback",  # system actor: the active scorer failed; engine fell back to defaults
        # v0.7.0 — governance. A change to who may *do* what, or see *which* NEs, is a change to
        # the perimeter itself: admin-only, before/after captured, and one row per change.
        "rbac.policy.update",  # admin: set, rolled back, or cleared the capability policy
        "scope.policy.update",  # admin: set, rolled back, or cleared the scoping policy
        # v0.8.0 — the feedback dataset's retention, and THE FIRST DESTRUCTIVE CONTROL IN THE
        # PRODUCT. Every other admin configuration here is reversible: `scorer_config` is
        # append-only and rollback is a pointer move, governance policies are versioned. LOWERING
        # RETENTION DELETES ROWS AND THERE IS NO ROLLBACK FOR A DELETE — an admin moving the
        # training tier from twelve months to three destroys nine months of human labels, the most
        # expensive and least reconstructible asset in the system. Both halves are recorded: the
        # preview the operator saw, and the reduction they then applied.
        "retention.preview",  # admin: read-only count of what a reduction would destroy
        "retention.change",  # admin: applied a retention policy (before/after captured)
        # system actor: a stored policy could not be parsed and the fail-safe engaged (the ceiling
        # for capabilities, deny-for-viewer/editor for scope). Recorded once per policy version, so
        # a silent degradation is impossible (DECISIONS #55).
        "governance.fallback",
        # v0.11.0 — champion/challenger. EXACTLY the actions that release made possible (DECISIONS
        # #162): promotion applied or refused, and — the seal becoming SPENDABLE — seal
        # construction and spend. `0012` kept seal access out of this chain because no principal
        # performed it; an admin approving a promotion is one, on a route, so the premise changed.
        # `holdout_access` stays the primary, append-only record; this is the operator-facing half.
        "promotion.applied",  # admin: a model version became the active scorer
        "promotion.refused",  # admin: a promotion was proposed and the evidence did not support it
        "seal.construct",  # system actor: the sealed holdout was cut, once, ever
        "seal.spend",  # the sealed membership was read; the query count moved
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
        # v0.22.0 — acknowledgements that change what is SHOWN (ADR #387, #388). A snooze is per
        # user and says which warning, for how long, and whether it was a security warning.
        "notice.snooze",
        "notice.unsnooze",
        "alarm.outlived.ack",
        # v0.22.0 — the trap catalogue (ADR #384, #385). A rule names and grades an OID or a
        # branch; an import writes many, and its row carries the counts and the file's digest,
        # never its contents.
        "catalogue.rule.set",
        "catalogue.rule.delete",
        "catalogue.import",
        # **Creating an organization is not here, and that is deliberate.** It is inventory
        # structure an admin edits, which is what `config.change` already names; a seventh action
        # would split one auditor question — *"what did an admin reconfigure?"* — across two
        # catalog entries. The window actions are separate because they answer a *different*
        # question, about who declared an outage and who agreed to it.
        #
        # v0.26.0 — what decides links, and autonomy (ADRs #405, #412, #413). Each is a change to
        # what the appliance does to every alarm, or an act it performed with nobody asking, so
        # each is a row: the switch of decider, a search started or stopped, autonomy set,
        # stopped by a person, or stopped by itself — and every act autonomy performed, one row
        # per act, with the model that performed it as the actor.
        "decider.set",
        "search.start",
        "search.stop",
        "autonomy.set",
        "autonomy.stop",
        "autonomy.suspend",
        "autonomy.grouping",
        "autonomy.naming",
        "autonomy.closing",
        "autonomy.severity",
        "situation.severity",
        # v0.27.0 — the league and the Pending state (ADRs #425, #428). An operator's answer to a
        # model's proposal is a gesture on two situations, one row per answer; the judge's change
        # of champion is a change to what decides every alarm, made with nobody asking, so it is a
        # row too, with the judge as the actor — and an admin's pin is a `decider.set`.
        "situation.proposal",  # a scope denial: the answer was never read
        "situation.proposal.accept",
        "situation.proposal.reject",
        "league.decide",
        *NOC_ACTIONS,  # the NOC plane's (ADRs #455-#461), `audit_noc.py`
    }
)

OUTCOMES: frozenset[str] = frozenset({"ok", "denied", "error"})

# Defense-in-depth: details must be redacted at the call site, but if any of these keys
# ever reach the writer they are dropped rather than persisted.
_FORBIDDEN_DETAIL_KEYS = frozenset(
    {
        "password",
        "new_password",
        "old_password",
        "session",
        "session_id",
        "token",
        "token_value",
        "secret",
        "community",
        "authorization",
        "cookie",
        "lease",  # ADR #455: a lease or a credential's fields, should a call site pass one
        "private_key",
        "passphrase",
    }
)


def redact_details(details: dict[str, Any] | None) -> dict[str, Any]:
    """Drop any forbidden key (a password, session id, token value, community string)."""
    if not details:
        return {}
    return {k: v for k, v in details.items() if k.lower() not in _FORBIDDEN_DETAIL_KEYS}


def canonical(entry: dict[str, Any]) -> str:
    """Deterministic serialization the entry hash commits to."""
    payload = {k: entry.get(k) for k in CANONICAL_KEYS}
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def compute_hash(prev_hash: str, canonical_str: str) -> str:
    return hashlib.sha256((prev_hash + canonical_str).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class VerifyResult:
    ok: bool
    checked: int
    first_broken_id: int | None
    reason: str | None
    final_hash: str

    def render(self) -> str:
        if self.ok:
            return f"audit chain OK: {self.checked} entries verified; final hash {self.final_hash}"
        return (
            f"audit chain BROKEN at id {self.first_broken_id}: {self.reason} "
            f"(after verifying {self.checked} entries)"
        )


def _row_entry(row: Mapping[str, Any]) -> dict[str, Any]:
    """Reconstruct the canonical field dict from a stored row (details as parsed JSON)."""
    return {
        "id": int(row["id"]),
        "ts": row["ts"],
        "actor": row["actor"],
        "role": row["role"],
        "source_ip": row["source_ip"],
        "action": row["action"],
        "object_type": row["object_type"],
        "object_id": row["object_id"],
        "outcome": row["outcome"],
        "details": json.loads(row["details"]),
    }


async def write_event(
    store: Store,
    *,
    ts: float,
    actor: str,
    role: str | None,
    source_ip: str | None,
    action: str,
    outcome: str,
    object_type: str | None = None,
    object_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> str:
    """Append one chained audit row. Caller holds ``store.lock`` (HTTP-side, serialized).

    Returns the new row's ``entry_hash``. The row id is reserved as ``MAX(id)+1`` under
    the lock so the id inside the canonical form matches the stored id; only the oldest
    rows are ever pruned, so this never collides with a live row.
    """
    assert action in ACTIONS, f"unknown audit action {action!r}"
    assert outcome in OUTCOMES, f"unknown audit outcome {outcome!r}"
    await store.audit_serialize()  # the CLI appends to the same chain from another process
    prev_hash = await store.audit_last_hash()
    next_id = await store.audit_next_id()
    entry = {
        "id": next_id,
        "ts": ts,
        "actor": actor,
        "role": role,
        "source_ip": source_ip,
        "action": action,
        "object_type": object_type,
        "object_id": object_id,
        "outcome": outcome,
        "details": redact_details(details),
    }
    entry_hash = compute_hash(prev_hash, canonical(entry))
    await store.audit_insert(entry, prev_hash, entry_hash, entry_mac(entry_hash))
    return entry_hash


async def verify_chain(store: Store) -> VerifyResult:
    """Walk the chain in id order; report the first row whose hash, linkage or seal is wrong."""
    try:
        sealed_from = await store.audit_sealed_from()
    except vault.VaultError as exc:
        return VerifyResult(False, 0, None, f"the audit anchor: {exc}", GENESIS_HASH)
    return verify_rows(await store.audit_all(), sealed_from=sealed_from)


def verify_rows(
    rows: Sequence[Mapping[str, Any]], *, sealed_from: int | None = None
) -> VerifyResult:
    """:func:`verify_chain` over rows already read. ``sealed_from``: the first id that must carry a
    seal; any row after a sealed one must carry one regardless."""
    checked = 0
    prev_hash = GENESIS_HASH
    final_hash = GENESIS_HASH
    sealed = False
    anchor = rekey_anchor(rows)  # ADR #544: rows before it are vouched for by the chain
    for row in rows:
        entry = _row_entry(row)
        stored_prev = row["prev_hash"]
        stored_entry = row["entry_hash"]
        rid = int(row["id"])
        # Linkage: each row's prev_hash must equal the previous row's entry_hash. The first
        # surviving row chains to genesis unless the log was pruned (then id != 1 and its
        # prev_hash is the archived boundary hash, which we accept as the new anchor).
        if checked == 0:
            if rid == 1 and stored_prev != GENESIS_HASH:
                return VerifyResult(False, checked, rid, "genesis prev_hash not zero", final_hash)
            prev_hash = stored_prev
        elif stored_prev != prev_hash:
            return VerifyResult(
                False, checked, rid, "prev_hash does not match previous entry_hash", final_hash
            )
        recomputed = compute_hash(stored_prev, canonical(entry))
        if recomputed != stored_entry:
            return VerifyResult(
                False, checked, rid, "entry_hash mismatch (row tampered)", final_hash
            )
        mac = row.get("mac")
        if mac is not None or sealed or (sealed_from is not None and rid >= sealed_from):
            if mac is None or not (rid < anchor or mac_ok(str(mac), stored_entry)):
                reason = "seal missing or wrong (row written without the secret key)"
                return VerifyResult(False, checked, rid, reason, final_hash)
            sealed = True
        prev_hash = stored_entry
        final_hash = stored_entry
        checked += 1
    return VerifyResult(True, checked, None, None, final_hash)


async def export_ndjson(store: Store) -> tuple[list[str], str]:
    """Return (NDJSON lines, final chain hash). Each line is one audit row without its seal:
    the export's contract is the hash chain, which anyone can check without the key."""
    rows = await store.audit_all()
    lines = [export_line(row) for row in rows]
    final_hash = rows[-1]["entry_hash"] if rows else GENESIS_HASH
    return lines, final_hash


def export_line(row: Mapping[str, Any]) -> str:
    """One exported row: every stored field but the seal, as canonical JSON."""
    fields = {k: v for k, v in dict(row).items() if k != "mac"}
    return json.dumps(fields, sort_keys=True, separators=(",", ":"))

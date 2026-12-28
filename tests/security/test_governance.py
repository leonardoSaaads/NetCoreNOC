"""v0.7.0 governance: the capability ceiling, visibility scoping, and their failure modes.

Findings F27-F33 of `docs/security/SECURITY-REVIEW-0.7.md`. The two properties this file exists
to prove:

1. **No stored policy can grant a capability outside a role's compiled ceiling** — property-based
   over generated and adversarial policies, and over rows written straight into the table behind
   the API's back.
2. **Nothing changes when no policy is stored** — the governance-parity gate.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

import walls
from netcorenoc.crosscutting import rbac, shaping
from netcorenoc.crosscutting.auditing import audit
from netcorenoc.crosscutting.identity import auth
from netcorenoc.store import Store

import apisource
import authutil
import paths
import util

BASE = 3_000_000.0


# --- helpers ------------------------------------------------------------------------------


async def _seed_network(store: Store) -> None:
    """Two NEs with alarms, in one situation, so scoping has a mixed-membership case to redact."""
    async with store.lock:
        for ip in ("10.0.0.1", "10.9.9.9"):
            await store.device_id(ip, BASE)
            ne_id = await store.ne_id(ip, BASE)
            await store.entity_level0(ne_id, ip, BASE)
        await store.commit()


async def _write_policy(
    client: httpx.AsyncClient, kind: str, document: dict[str, object]
) -> httpx.Response:
    return await client.post(f"/api/{kind}", json={"document": document, "note": "test"})


async def _store_policy_directly(store: Store, kind: str, document: dict[str, object]) -> int:
    """Insert and activate a policy **bypassing the API entirely**.

    This is the adversary who has the database file, or a future second write path, or a bad
    migration. Under the ceiling-intersection model it must change nothing about what a role can
    reach beyond its ceiling (DECISIONS #53).
    """
    text = json.dumps(document, sort_keys=True, separators=(",", ":"))
    async with store.lock:
        policy_id = await store.insert_governance_policy(kind, text, "x" * 64, None, BASE, "")
        await store.set_active_governance_policy(kind, policy_id, None, BASE)
        await store.commit()
    return policy_id


# --- F27: privilege escalation via a stored policy is structurally impossible ---------------


@settings(max_examples=250, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    role_grants=st.dictionaries(
        st.sampled_from(["viewer", "editor", "admin", "root", "", "ADMIN"]),
        st.lists(
            st.sampled_from(
                [*sorted(rbac.PERMISSIONS), "users.manage", "audit.read", "not.a.capability", ""]
            ),
            max_size=8,
        ),
        max_size=4,
    ),
    principal_grants=st.dictionaries(
        st.sampled_from(["user:1", "token:1", "user:999", "*", "admin"]),
        st.lists(st.sampled_from([*sorted(rbac.PERMISSIONS), "audit.prune"]), max_size=6),
        max_size=3,
    ),
)
def test_f27_no_generated_policy_resolves_above_the_ceiling(
    role_grants: dict[str, list[str]], principal_grants: dict[str, list[str]]
) -> None:
    """THE ceiling invariant, property-based: `resolved ⊆ ceiling(role)`, for every input.

    The strategies deliberately include capabilities a role must never hold (`users.manage` and
    `audit.read` for a viewer), unknown roles, unknown capabilities, empty strings, and a
    wildcard-looking principal — none of which is special-cased anywhere, because the intersection
    makes them all inert rather than requiring a rule per case.
    """
    document = json.dumps({"version": 1, "roles": role_grants, "principals": principal_grants})
    policy = rbac.parse_capability_policy(document)
    for role in ("viewer", "editor", "admin"):
        for ref in (None, "user:1", "token:1", "user:999"):
            resolved = rbac.resolve_capabilities(role, ref, policy)
            above = resolved - rbac.ceiling(role)
            assert not above, f"{role}/{ref} resolved outside its ceiling: {sorted(above)}"


def test_f27_a_policy_naming_an_above_ceiling_capability_is_inert() -> None:
    """The concrete case: handing `viewer` every admin capability changes nothing."""
    document = json.dumps({"version": 1, "roles": {"viewer": sorted(rbac.PERMISSIONS)}})
    policy = rbac.parse_capability_policy(document)
    resolved = rbac.resolve_capabilities("viewer", None, policy)
    assert resolved == rbac.ceiling("viewer")
    for capability in ("users.manage", "audit.read", "config.write", "scorer.write", "rbac.write"):
        assert capability not in resolved


def test_f27_a_policy_can_only_narrow() -> None:
    """Removing works, re-enabling up to the ceiling works, going above it does not."""
    narrowed = rbac.parse_capability_policy(
        json.dumps({"version": 1, "roles": {"editor": ["stats.read"]}})
    )
    assert rbac.resolve_capabilities("editor", None, narrowed) == frozenset({"stats.read"})

    restored = rbac.parse_capability_policy(
        json.dumps({"version": 1, "roles": {"editor": sorted(rbac.ceiling("editor"))}})
    )
    assert rbac.resolve_capabilities("editor", None, restored) == rbac.ceiling("editor")


async def test_f27_policy_written_directly_to_the_db_cannot_escalate(store: Store) -> None:
    """The adversary who bypasses the API: a hand-written row grants a viewer nothing.

    This is the case a write-time validation check cannot cover, and the reason the guarantee is
    an intersection instead (DECISIONS #53).
    """
    _engine, _queue, app = await authutil.make_env(store)
    await _store_policy_directly(
        store,
        "rbac",
        {"version": 1, "roles": {"viewer": ["users.manage", "audit.read", "rbac.write"]}},
    )
    viewer = await authutil.client_as(app, "viewer")
    try:
        for method, path in (
            ("GET", "/api/users"),
            ("GET", "/api/audit"),
            ("GET", "/api/rbac"),
        ):
            resp = await viewer.request(method, path)
            assert resp.status_code == 403, (path, resp.status_code)
    finally:
        await viewer.aclose()


async def test_f27_rbac_and_scope_write_are_admin_only(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    for role in ("viewer", "editor"):
        client = await authutil.client_as(app, role)
        try:
            for path in ("/api/rbac", "/api/scope"):
                assert (await client.get(path)).status_code == 403
                assert (await client.post(path, json={"clear": True})).status_code == 403
        finally:
            await client.aclose()


async def test_f27_denied_governance_attempts_are_audited(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    viewer = await authutil.client_as(app, "viewer")
    try:
        await viewer.get("/api/rbac")
        await viewer.get("/api/scope")
    finally:
        await viewer.aclose()
    async with store.lock:
        rows = [(r["action"], r["outcome"]) for r in await store.audit_all()]
    assert ("rbac.policy.update", "denied") in rows
    assert ("scope.policy.update", "denied") in rows


def test_the_admin_role_is_never_narrowed_and_an_admin_token_is() -> None:
    """DECISIONS #443 (superseding #64): a person with the admin role holds the whole ceiling.

    A role entry for admin and a principal entry for an admin person are inert — the resolver does
    not read them — while a service token of the admin role is narrowed like any other program,
    with no recovery set unioned back (a narrowed program that kept `rbac.write` could widen
    itself, which is what narrowing it is meant to prevent).
    """
    stripped = rbac.parse_capability_policy(
        json.dumps(
            {
                "version": 1,
                "roles": {"admin": []},
                "principals": {"user:1": [], "token:9": ["stats.read"]},
            }
        )
    )
    assert rbac.resolve_capabilities("admin", None, stripped) == rbac.ceiling("admin")
    assert rbac.resolve_capabilities("admin", "user:1", stripped) == rbac.ceiling("admin")
    assert rbac.resolve_capabilities("admin", "token:9", stripped) == frozenset({"stats.read"})
    # The write-time check names the entry rather than storing something that will do nothing.
    assert rbac.FIXED_ROLE_REFUSAL in rbac.capability_policy_errors(stripped)


# --- F28: one decision site --------------------------------------------------------------


def test_f28_no_role_comparison_outside_rbac() -> None:
    """No authorization decision may be made by comparing a role anywhere but in `rbac.py`.

    `shaping.py` legitimately compares *rank* for field coarsening (a presentation rule, not an
    authorization one) and checks `role == "admin"` for the never-scoped exemption, so it is
    excluded; `api.py` is the file that must never grow a second decision.
    """
    source = apisource.api_source()
    for forbidden in ('role == "admin"', "role == 'admin'", "ROLE_RANK[", "role_allows("):
        assert forbidden not in source, (
            f"api.py contains {forbidden!r}: authorization must go through "
            "rbac.resolve_capabilities(), never a role comparison (F28)"
        )
    assert "rbac.resolve_capabilities(" in source


async def test_f28_scope_policy_grants_no_capability(store: Store) -> None:
    """Scope and authorization are independent: being in scope is not being authorized."""
    _engine, _queue, app = await authutil.make_env(store)
    await _seed_network(store)
    await _store_policy_directly(
        store, "scope", {"version": 1, "roles": {"viewer": ["10.0.0.0/8"]}}
    )
    viewer = await authutil.client_as(app, "viewer")
    try:
        assert (await viewer.get("/api/situations")).status_code == 200  # still viewer-readable
        assert (await viewer.get("/api/users")).status_code == 403  # still not an admin
        assert (await viewer.get("/api/audit")).status_code == 403
    finally:
        await viewer.aclose()


# --- F29: fail-safe in both directions, and never a lockout --------------------------------


async def test_f29_malformed_capability_policy_falls_back_to_the_ceiling(store: Store) -> None:
    """Capabilities fail *safe*, not closed: to the shipped baseline, with a warning and a row."""
    _engine, _queue, app = await authutil.make_env(store)
    await _store_policy_directly(store, "rbac", {"version": 1, "roles": "not-a-mapping"})
    editor = await authutil.client_as(app, "editor")
    admin = await authutil.client_as(app, "admin")
    try:
        # Everything an editor could do before, it can still do — v0.6.0 behaviour exactly.
        assert (await editor.get("/api/situations")).status_code == 200
        assert (await editor.get("/api/users")).status_code == 403  # and still no more than that
        stats = (await admin.get("/api/stats")).json()
        assert any("capability policy could not be read" in w for w in stats["warnings"])
        # The admin can always reach the repair path.
        assert (await admin.get("/api/rbac")).json()["malformed"] is True
        assert (await admin.post("/api/rbac", json={"clear": True})).status_code == 200
    finally:
        await editor.aclose()
        await admin.aclose()
    async with store.lock:
        rows = [(r["action"], r["outcome"]) for r in await store.audit_all()]
    assert ("governance.fallback", "error") in rows


async def test_f29_malformed_scope_policy_denies_viewer_and_editor(store: Store) -> None:
    """Scope fails *closed*: viewers and editors see nothing, and admin is untouched."""
    engine, queue, app = await authutil.make_env(store)
    await util.drive(engine, queue, util.fixture_events("fiber_cut.json", BASE))
    await _store_policy_directly(store, "scope", {"version": 1, "roles": ["wrong", "shape"]})
    viewer = await authutil.client_as(app, "viewer")
    admin = await authutil.client_as(app, "admin")
    try:
        assert (await viewer.get("/api/situations")).json() == []
        assert (await viewer.get("/api/entities")).json() == []
        assert (await viewer.get("/api/graph")).json()["nodes"] == []
        assert (await viewer.get("/api/stats")).json()["devices"] == 0
        # Admin is never scoped — which is what makes denying viewers safe.
        assert (await admin.get("/api/entities")).json() != []
        assert (await admin.get("/api/scope")).json()["malformed"] is True
        assert (await admin.post("/api/scope", json={"clear": True})).status_code == 200
        assert (await viewer.get("/api/entities")).json() != []  # repaired on the next request
    finally:
        await viewer.aclose()
        await admin.aclose()


async def test_f29_admin_cannot_be_locked_out_by_a_well_formed_policy(store: Store) -> None:
    """The lockout the malformed-policy fallback would never catch (DECISIONS #443).

    Under #64 an admin stripped by a stored policy kept only `rbac.*` and `scope.*` — reachable at
    the API, unreachable in the console, whose People & access screen needs `users.manage`. Now a
    stored admin entry (an older version's, or a hand-edited database's) is inert, and the write
    routes refuse to store a new one.
    """
    _engine, _queue, app = await authutil.make_env(store)
    await _store_policy_directly(store, "rbac", {"version": 1, "roles": {"admin": []}})
    admin = await authutil.client_as(app, "admin")
    try:
        for path in ("/api/users", "/api/audit", "/api/config", "/api/rbac", "/api/stats"):
            assert (await admin.get(path)).status_code == 200, path
        me = (await admin.get("/api/me")).json()
        assert set(me["capabilities"]) == rbac.ceiling("admin")
        refused = await admin.post(
            "/api/rbac/subject", json={"subject": "role:admin", "capabilities": ["self.read"]}
        )
        assert refused.status_code == 400 and "admin role" in refused.json()["detail"]
        admin_id = me["user_id"]
        refused = await admin.post(
            "/api/rbac/subject", json={"subject": f"user:{admin_id}", "capabilities": []}
        )
        assert refused.status_code == 400
        refused = await _write_policy(
            admin, "rbac", {"version": 1, "principals": {f"user:{admin_id}": ["self.read"]}}
        )
        assert refused.status_code == 400
        # Clearing the stale entry is always allowed.
        cleared = await admin.post("/api/rbac/subject", json={"subject": "role:admin"})
        assert cleared.status_code == 200, cleared.text
    finally:
        await admin.aclose()


# --- F30: session staleness ----------------------------------------------------------------


async def test_f30_revoked_capability_does_not_survive_an_open_session(store: Store) -> None:
    """A capability taken away lands on the very next request of an already-open session."""
    _engine, _queue, app = await authutil.make_env(store)
    editor = await authutil.client_as(app, "editor")
    admin = await authutil.client_as(app, "admin")
    try:
        assert (await editor.get("/api/situations")).status_code == 200
        resp = await _write_policy(
            admin,
            "rbac",
            {"version": 1, "roles": {"editor": ["self.read", "stats.read"]}},
        )
        assert resp.status_code == 200, resp.text
        # Same cookie, same session, no re-login: the next request is already governed.
        assert (await editor.get("/api/situations")).status_code == 403
        assert (await editor.get("/api/stats")).status_code == 200
    finally:
        await editor.aclose()
        await admin.aclose()


async def test_f30_scope_change_takes_effect_on_the_next_request(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    await _seed_network(store)
    viewer = await authutil.client_as(app, "viewer")
    admin = await authutil.client_as(app, "admin")
    try:
        assert len((await viewer.get("/api/entities")).json()) == 2
        await _write_policy(admin, "scope", {"version": 1, "roles": {"viewer": ["10.0.0.1"]}})
        assert len((await viewer.get("/api/entities")).json()) == 1
        await admin.post("/api/scope", json={"clear": True})
        assert len((await viewer.get("/api/entities")).json()) == 2
    finally:
        await viewer.aclose()
        await admin.aclose()


# --- F31: provenance and audit integrity ---------------------------------------------------


async def test_f31_policy_history_is_append_only_and_survives_a_clear(
    store: Store, db_url: str
) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        await _write_policy(admin, "rbac", {"version": 1, "roles": {"viewer": ["self.read"]}})
        await admin.post("/api/rbac", json={"clear": True})
        body = (await admin.get("/api/rbac")).json()
        assert body["configured"] is False  # back to the shipped baseline...
        assert len(body["history"]) == 1  # ...but the record of what was active survives
    finally:
        await admin.aclose()
    async with store.lock:
        for sql in (
            "UPDATE governance_policy SET document='{}' WHERE id=1",
            "DELETE FROM governance_policy WHERE id=1",
        ):
            await walls.assert_append_only(store, db_url, sql)
    assert (await audit.verify_chain(store)).ok


async def test_f31_every_policy_change_is_attributable(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        await _write_policy(admin, "rbac", {"version": 1, "roles": {"viewer": ["self.read"]}})
        await _write_policy(admin, "scope", {"version": 1, "roles": {"viewer": ["10.0.0.0/8"]}})
        await admin.post("/api/rbac", json={"clear": True})
    finally:
        await admin.aclose()
    async with store.lock:
        rows = [dict(r) for r in await store.audit_all()]
    policy_rows = [r for r in rows if r["action"].endswith(".policy.update")]
    assert len(policy_rows) == 3
    for row in policy_rows:
        details = json.loads(row["details"])
        assert row["actor"] == authutil.ROLE_USER["admin"] and row["role"] == "admin"
        assert details["action"] in ("applied", "rolled back", "cleared")
        assert "before" in details and "after" in details


async def test_f31_prune_does_not_touch_the_policy_tables(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    admin = await authutil.client_as(app, "admin")
    try:
        await _write_policy(admin, "rbac", {"version": 1, "roles": {"viewer": ["self.read"]}})
    finally:
        await admin.aclose()
    async with store.lock:
        await store.prune(BASE + 10_000_000.0, retention_s=1.0)
        await store.prune_audit(BASE + 10_000_000.0)
        cur = await store.conn.execute("SELECT COUNT(*) FROM governance_policy")
        row = await cur.fetchone()
    assert row is not None and row[0] == 1


# --- F32: scope bypass and existence disclosure --------------------------------------------


async def test_f32_out_of_scope_detail_is_indistinguishable_from_nonexistent(
    store: Store,
) -> None:
    """No existence oracle: status, body, and headers are identical for the two cases."""
    engine, queue, app = await authutil.make_env(store)
    await util.drive(engine, queue, util.fixture_events("fiber_cut.json", BASE))
    admin = await authutil.client_as(app, "admin")
    viewer = await authutil.client_as(app, "viewer")
    try:
        sid = (await admin.get("/api/situations")).json()[0]["id"]
        # Scope the viewer to an address range that matches nothing in the fixture.
        await _write_policy(admin, "scope", {"version": 1, "roles": {"viewer": ["203.0.113.0/24"]}})
        out_of_scope = await viewer.get(f"/api/situations/{sid}")
        nonexistent = await viewer.get("/api/situations/999999")
        assert out_of_scope.status_code == nonexistent.status_code == 404
        assert out_of_scope.json() == nonexistent.json()
        # The same for an NE detail.
        ne_out = await viewer.get("/api/entities/1")
        ne_missing = await viewer.get("/api/entities/999999")
        assert ne_out.status_code == ne_missing.status_code == 404
        assert ne_out.json() == ne_missing.json()
    finally:
        await admin.aclose()
        await viewer.aclose()


async def test_f32_redacted_members_disclose_no_identifier(store: Store) -> None:
    """A mixed-membership situation redacts to a count and classes — no id, address, or key."""
    engine, queue, app = await authutil.make_env(store)
    await util.drive(engine, queue, util.fixture_events("fiber_cut.json", BASE))
    admin = await authutil.client_as(app, "admin")
    viewer = await authutil.client_as(app, "viewer")
    try:
        sits = (await admin.get("/api/situations")).json()
        sid = max(sits, key=lambda s: s["alarm_count"])["id"]
        detail = (await admin.get(f"/api/situations/{sid}")).json()
        ips = sorted({a["device_ip"] for a in detail["alarms"]})
        assert len(ips) > 1, "need a multi-NE situation for this to mean anything"
        visible_ip, *hidden_ips = ips

        await _write_policy(admin, "scope", {"version": 1, "roles": {"viewer": [visible_ip]}})
        scoped = await viewer.get(f"/api/situations/{sid}")
        assert scoped.status_code == 200
        body = scoped.json()
        assert body["redacted_members"]["count"] > 0
        # Nothing identifying an out-of-scope NE appears anywhere in the body, at any depth.
        blob = json.dumps(body)
        for hidden in hidden_ips:
            assert hidden not in blob, f"out-of-scope address {hidden} leaked into the response"
        # ADR #476: nor in the list row's probable root, and a viewer reads even its own element
        # as a network.
        row = next(r for r in (await viewer.get("/api/situations")).json() if r["id"] == sid)
        assert {"root_class", "device_label", "root_port"} <= set(row)
        for address in ips:
            assert address not in json.dumps(row), f"{address} named by the list row's root"
        # Links to redacted members are withheld, so no alarm id survives as a dangling reference.
        visible_ids = {a["id"] for a in body["alarms"]}
        for link in body["links"]:
            assert link["alarm_a"] in visible_ids and link["alarm_b"] in visible_ids
    finally:
        await admin.aclose()
        await viewer.aclose()


async def test_f32_aggregates_are_computed_over_the_in_scope_set(store: Store) -> None:
    """No volume oracle: out-of-scope activity cannot move a scoped viewer's counters."""
    engine, queue, app = await authutil.make_env(store)
    await util.drive(engine, queue, util.fixture_events("fiber_cut.json", BASE))
    admin = await authutil.client_as(app, "admin")
    viewer = await authutil.client_as(app, "viewer")
    try:
        global_stats = (await admin.get("/api/stats")).json()
        entities = (await admin.get("/api/entities")).json()
        one_ip = entities[0]["ip"]
        await _write_policy(admin, "scope", {"version": 1, "roles": {"viewer": [one_ip]}})
        scoped = (await viewer.get("/api/stats")).json()
        assert scoped["devices"] == 1 < global_stats["devices"]
        assert scoped["active_alarms"] < global_stats["active_alarms"]
        assert scoped["classes"] <= global_stats["classes"]
        assert scoped["open_situations"] <= global_stats["open_situations"]
    finally:
        await admin.aclose()
        await viewer.aclose()


async def test_f32_every_ne_bearing_read_is_filtered(store: Store) -> None:
    """The sweep: no NE-bearing read path may forget the filter."""
    engine, queue, app = await authutil.make_env(store)
    await util.drive(engine, queue, util.fixture_events("fiber_cut.json", BASE))
    admin = await authutil.client_as(app, "admin")
    viewer = await authutil.client_as(app, "viewer")
    try:
        entities = (await admin.get("/api/entities")).json()
        assert len(entities) > 1
        one_ip = entities[0]["ip"]
        hidden_ips = {e["ip"] for e in entities[1:]}
        await _write_policy(admin, "scope", {"version": 1, "roles": {"viewer": [one_ip]}})
        for path in ("/api/entities", "/api/graph", "/api/timeline", "/api/situations"):
            blob = json.dumps((await viewer.get(path)).json())
            for hidden in hidden_ips:
                assert hidden not in blob, f"{path} leaked out-of-scope address {hidden}"
        # A graph edge needs BOTH ends in scope, or it would draw a line to an invisible node.
        graph = (await viewer.get("/api/graph")).json()
        node_ids = {n["id"] for n in graph["nodes"]}
        for edge in graph["edges"]:
            assert edge["a_id"] in node_ids and edge["b_id"] in node_ids
    finally:
        await admin.aclose()
        await viewer.aclose()


async def test_f32_admin_is_never_scoped(store: Store) -> None:
    engine, queue, app = await authutil.make_env(store)
    await util.drive(engine, queue, util.fixture_events("fiber_cut.json", BASE))
    admin = await authutil.client_as(app, "admin")
    try:
        before = (await admin.get("/api/entities")).json()
        # A policy that names admin explicitly is rejected as meaningless, and one that scopes
        # every role still leaves admin whole.
        rejected = await _write_policy(admin, "scope", {"version": 1, "roles": {"admin": []}})
        assert rejected.status_code == 400
        await _store_policy_directly(
            store, "scope", {"version": 1, "roles": {"admin": [], "viewer": []}}
        )
        assert (await admin.get("/api/entities")).json() == before
    finally:
        await admin.aclose()


def test_f32_scoping_is_not_tenant_isolation_is_documented() -> None:
    """The isolation over-claim control: the limit must be stated where operators will read it."""
    import re

    root = paths.REPO_ROOT
    for relative in (
        # v0.15.0: SCOPE-0.7.md, DESIGN.md and security/threat-model.md are deleted (#197, #198).
        # The control is that the limit is stated where an OPERATOR reads it, not that it is
        # stated in seven files, so it follows the readers rather than being relaxed: the three
        # deleted homes become the one page that replaced all of docs/security/.
        "docs/security.md",
        "README.md",
        "MIGRATION.md",
        # v0.13.0: index.html is a mount point and carries no copy. The claim moved to the
        # module that renders the Governance screen, which is where an operator reads it — and
        # that is what this control is about, not which file it lives in.
        # v0.25.0: the Visibility tab of People & access (ADR #403).
        "src/netcorenoc/ui/app/views/admin/people/visibility.js",
        "src/netcorenoc/crosscutting/shaping/__init__.py",
    ):
        # Normalise typesetting before matching: strip Markdown/HTML emphasis and collapse
        # whitespace, so "**NOT** tenant isolation" and a line-wrapped "NOT tenant\n isolation"
        # both count. The claim is what must be present; how it is formatted is not the control.
        raw = (root / relative).read_text(encoding="utf-8")
        text = re.sub(r"\s+", " ", re.sub(r"[*_`]|</?[a-z]+>", "", raw))
        assert re.search(r"\bnot tenant isolation\b", text, re.IGNORECASE), (
            f"{relative} must state that visibility scoping is NOT tenant isolation"
        )


# --- F33: the hot path gained nothing ------------------------------------------------------


def test_f33_receiver_does_not_import_the_governance_modules() -> None:
    source = util.module_path("receiver.py").read_text(encoding="utf-8")
    for forbidden in ("rbac", "shaping", "governance"):
        assert forbidden not in source, f"receiver.py must not reference {forbidden!r} (F33)"


def test_f33_datagram_received_gained_nothing() -> None:
    """The v0.6.0 F24 assertion, extended with the governance identifiers."""
    import inspect

    from netcorenoc.ingest.wire.receiver import TrapReceiver

    source = inspect.getsource(TrapReceiver.datagram_received)
    for forbidden in (
        "rbac",
        "shaping",
        "scope",
        "capabilit",
        "policy",
        "await",
        "lock",
        "execute",
    ):
        assert forbidden not in source, (
            f"datagram_received must not contain {forbidden!r}: ingestion is sacred (F33)"
        )


def test_f33_engine_and_learning_are_untouched_by_governance() -> None:
    for module in ("main.py", "learn.py", "correlate.py", "scoring.py", "rootcause.py"):
        source = util.module_path(module).read_text(encoding="utf-8")
        for forbidden in ("resolve_capabilities", "visible_nes", "governance_policy"):
            assert forbidden not in source, (
                f"{module} references {forbidden!r}: governance is HTTP-side only (F33)"
            )


# --- the governance-parity gate ------------------------------------------------------------


async def test_empty_policy_resolves_exactly_to_the_v060_behaviour(store: Store) -> None:
    """With no policy stored, the resolver agrees with v0.6.0's `role_allows` for every pair.

    This is the parity gate stated as an equality rather than as a spot check: it is what lets the
    authorization matrix keep generating its expectations from `role_allows` and still describe
    what the server actually enforces.
    """
    await authutil.make_env(store)
    for role in rbac.ROLE_RANK:
        resolved = rbac.resolve_capabilities(role, None, None)
        for capability in rbac.PERMISSIONS:
            assert (capability in resolved) == rbac.role_allows(role, capability), (
                role,
                capability,
            )


async def test_no_governance_rows_on_a_fresh_database(store: Store) -> None:
    """A fresh install carries no policy, so it behaves exactly as v0.6.0 did."""
    async with store.lock:
        assert await store.active_governance_ids() == {}
        cur = await store.conn.execute("SELECT COUNT(*) FROM governance_policy")
        row = await cur.fetchone()
    assert row is not None and row[0] == 0


def test_unset_and_empty_are_different_statements() -> None:
    """DECISIONS #54: "no policy" and "a policy allowing nothing" must not collapse together."""
    unset = rbac.parse_capability_policy(json.dumps({"version": 1, "roles": {}}))
    empty = rbac.parse_capability_policy(json.dumps({"version": 1, "roles": {"viewer": []}}))
    assert rbac.resolve_capabilities("viewer", None, unset) == rbac.ceiling("viewer")
    assert rbac.resolve_capabilities("viewer", None, empty) == frozenset()

    unset_scope = shaping.parse_scope_policy(json.dumps({"version": 1, "roles": {}}))
    empty_scope = shaping.parse_scope_policy(json.dumps({"version": 1, "roles": {"viewer": []}}))
    nes = [{"id": 1, "ip": "10.0.0.1", "label": None}]
    assert shaping.visible_nes("viewer", None, unset_scope, nes).unrestricted
    resolved = shaping.visible_nes("viewer", None, empty_scope, nes)
    assert not resolved.unrestricted and resolved.ne_ids == frozenset()


# --- the scope model itself ----------------------------------------------------------------


NES = [
    {"id": 1, "ip": "10.0.0.1", "label": "core-1"},
    {"id": 2, "ip": "10.0.1.5", "label": None},
    {"id": 3, "ip": "192.168.4.9", "label": "lab-a"},
]


@pytest.mark.parametrize(
    ("selector", "expected"),
    [
        ("ne:2", {2}),
        ("10.0.0.1", {1}),
        ("10.0.0.0/16", {1, 2}),
        ("192.168.0.0/16", {3}),
        # v0.7.1 (F35, DECISIONS #66): a glob resolves against the **address**, never the operator
        # label — the label is written by `POST /api/labels`, an `editor` route, so reading it here
        # made the scoped role an author of its own scope. A label glob now selects nothing.
        ("core-*", set()),
        ("lab-*", set()),
        ("10.0.*", {1, 2}),  # an address glob still works, and is the supported form
        ("*", {1, 2, 3}),
        ("nonsense", set()),
        ("10.0.0.0/99", set()),  # an unparseable CIDR hides NEs rather than revealing them
    ],
)
def test_scope_selector_forms(selector: str, expected: set[int]) -> None:
    policy = shaping.parse_scope_policy(json.dumps({"version": 1, "roles": {"viewer": [selector]}}))
    assert shaping.visible_nes("viewer", None, policy, NES).ne_ids == frozenset(expected)


def test_scope_layers_union_and_an_unset_layer_expresses_no_opinion() -> None:
    """DECISIONS #63, the four cases that reading the spec literally would get wrong."""

    def resolve(document: dict[str, object]) -> shaping.Scope:
        return shaping.visible_nes(
            "viewer", "user:7", shaping.parse_scope_policy(json.dumps(document)), NES
        )

    # Both unset -> everything (parity).
    assert resolve({"version": 1}).unrestricted
    # Role set only -> the role's set.
    assert resolve({"version": 1, "roles": {"viewer": ["ne:1"]}}).ne_ids == frozenset({1})
    # Principal set only -> the principal's set. A literal union with "all" would return
    # everything here, making a per-principal restriction impossible to express.
    assert resolve({"version": 1, "principals": {"user:7": ["ne:3"]}}).ne_ids == frozenset({3})
    # Both set -> the union (the "additionally sees the lab range" case).
    assert resolve(
        {"version": 1, "roles": {"viewer": ["ne:1"]}, "principals": {"user:7": ["ne:3"]}}
    ).ne_ids == frozenset({1, 3})


def test_per_principal_capability_restriction_never_widens() -> None:
    """The P1 layer is an intersection too, so it can only take away."""
    policy = rbac.parse_capability_policy(
        json.dumps(
            {
                "version": 1,
                "roles": {"editor": sorted(rbac.ceiling("editor"))},
                "principals": {"user:7": ["stats.read", "users.manage", "audit.read"]},
            }
        )
    )
    resolved = rbac.resolve_capabilities("editor", "user:7", policy)
    assert resolved == frozenset({"stats.read"})  # the admin capabilities named are inert
    # A different principal of the same role is unaffected by user:7's restriction.
    assert rbac.resolve_capabilities("editor", "user:8", policy) == rbac.ceiling("editor")


# --- malformed-policy handling, exhaustively -----------------------------------------------
#
# These are the branches that run when something has already gone wrong, so they are the ones
# least likely to be exercised by accident and the most costly to get wrong: a parser that raised
# on the authorization path would turn a bad row into an outage, and one that silently returned an
# empty policy would look like "no policy" and quietly fall back to the ceiling without a warning.


@pytest.mark.parametrize(
    ("document", "fragment"),
    [
        ("not json at all", "not valid JSON"),
        ("[1, 2, 3]", "not an object"),
        ('"a string"', "not an object"),
        ("null", "not an object"),
        ('{"version": 2}', "unsupported capability policy version"),
        ('{"version": "1"}', "unsupported capability policy version"),
        ('{"version": 1, "roles": []}', "must map a subject to a list"),
        ('{"version": 1, "roles": {"viewer": "stats.read"}}', "must map a subject to a list"),
        ('{"version": 1, "roles": {"viewer": [1, 2]}}', "must map a subject to a list"),
        ('{"version": 1, "principals": 7}', "must map a subject to a list"),
        ('{"version": 1, "principals": {"user:1": {"a": 1}}}', "must map a subject to a list"),
    ],
)
def test_malformed_capability_documents_never_raise_and_fall_back(
    document: str, fragment: str
) -> None:
    policy = rbac.parse_capability_policy(document)
    assert policy.malformed and fragment in policy.reason
    # The fail-safe: every role keeps exactly its compiled ceiling — nobody gains, nobody is
    # locked out, and the reason is operator-facing text rather than policy content.
    for role in rbac.ROLE_RANK:
        assert rbac.resolve_capabilities(role, "user:1", policy) == rbac.ceiling(role)
    assert rbac.capability_policy_errors(policy) == [policy.reason]


@pytest.mark.parametrize(
    ("document", "fragment"),
    [
        ("{oops", "not valid JSON"),
        ("42", "not an object"),
        ('{"version": 9}', "unsupported scope policy version"),
        ('{"version": 1, "roles": "everything"}', "must map a subject to a list"),
        ('{"version": 1, "roles": {"viewer": [7]}}', "must map a subject to a list"),
        ('{"version": 1, "principals": {"user:1": "10.0.0.0/8"}}', "must map a subject to a list"),
    ],
)
def test_malformed_scope_documents_never_raise_and_deny(document: str, fragment: str) -> None:
    policy = shaping.parse_scope_policy(document)
    assert policy.malformed and fragment in policy.reason
    # The opposite fail-safe: viewer/editor see nothing, admin is untouched.
    for role in ("viewer", "editor"):
        resolved = shaping.visible_nes(role, "user:1", policy, NES)
        assert not resolved.unrestricted and resolved.ne_ids == frozenset()
    assert shaping.visible_nes("admin", "user:1", policy, NES).unrestricted
    assert shaping.scope_policy_errors(policy) == [policy.reason]


def test_write_time_validation_names_the_problem_without_being_the_control() -> None:
    """`capability_policy_errors` is a usability affordance; the intersection is the control."""
    policy = rbac.parse_capability_policy(
        json.dumps(
            {
                "version": 1,
                "roles": {"viewer": ["users.manage", "not.a.capability"], "wizard": ["self.read"]},
                "principals": {"alice": ["self.read"], "user:1": ["nope.nope"]},
            }
        )
    )
    problems = rbac.capability_policy_errors(policy)
    joined = " | ".join(problems)
    assert "above the 'viewer' ceiling" in joined  # named, and inert either way
    assert "unknown capability 'not.a.capability'" in joined
    assert "unknown role 'wizard'" in joined
    assert "principal 'alice' must be" in joined
    assert "unknown capability 'nope.nope'" in joined
    # And the policy that produced all those complaints still cannot escalate anyone.
    for role in rbac.ROLE_RANK:
        assert rbac.resolve_capabilities(role, "user:1", policy) <= rbac.ceiling(role)


def test_scope_write_time_validation_flags_admin_and_bad_principals() -> None:
    policy = shaping.parse_scope_policy(
        json.dumps(
            {"version": 1, "roles": {"admin": [], "wizard": []}, "principals": {"bob": ["ne:1"]}}
        )
    )
    joined = " | ".join(shaping.scope_policy_errors(policy))
    assert "role 'admin' cannot be scoped" in joined
    assert "unknown role 'wizard'" in joined
    assert "principal 'bob' must be" in joined


def test_a_well_formed_policy_reports_no_problems() -> None:
    good = rbac.parse_capability_policy(
        json.dumps({"version": 1, "roles": {"viewer": ["stats.read"]}, "principals": {}})
    )
    assert rbac.capability_policy_errors(good) == []
    good_scope = shaping.parse_scope_policy(
        json.dumps({"version": 1, "roles": {"viewer": ["10.0.0.0/8"]}})
    )
    assert shaping.scope_policy_errors(good_scope) == []


def test_an_unknown_role_resolves_to_nothing() -> None:
    """Deny-by-default survives governance: a role outside `ROLE_RANK` holds no capability."""
    assert rbac.ceiling("wizard") == frozenset()
    assert rbac.resolve_capabilities("wizard", None, None) == frozenset()
    policy = rbac.parse_capability_policy(
        json.dumps({"version": 1, "roles": {"wizard": sorted(rbac.PERMISSIONS)}})
    )
    assert rbac.resolve_capabilities("wizard", None, policy) == frozenset()


# --- F30 (continued): the live stream re-evaluates, it does not trust its connect-time grant ---
#
# httpx's ASGITransport cannot deliver partial bodies of an infinite response, so — exactly as
# `test_shaping.py::test_sse_stream_graph_is_shaped_for_viewer` already does — the app is driven
# directly and body chunks are collected until enough update events have arrived.


class _StopSSEError(Exception):
    """Break out of the infinite SSE generator once enough update events are captured."""


async def _sse_updates(
    app: object,
    cookie: str,
    *,
    want: int,
    between: Callable[[], Awaitable[None]] | None = None,
) -> list[dict[str, Any]]:
    """Collect `want` SSE update payloads, optionally running `between()` after the first.

    `between` is how a policy is written *while the stream is open*, which is the whole point: a
    connection that keeps serving its connect-time grant is a standing exemption from the policy.
    """
    scope_env: dict[str, Any] = {
        "type": "http",
        "http_version": "1.1",
        "method": "GET",
        "path": "/api/events",
        "raw_path": b"/api/events",
        "query_string": b"",
        "headers": [
            (b"cookie", f"{auth.COOKIE_NAME}={cookie}".encode()),
            (b"host", b"testserver"),
        ],
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
        "scheme": "http",
    }
    updates: list[dict[str, Any]] = []
    buffer = b""
    sent_request = False
    never = asyncio.Event()

    async def receive() -> dict[str, Any]:
        nonlocal sent_request
        if not sent_request:
            sent_request = True
            return {"type": "http.request", "body": b"", "more_body": False}
        await never.wait()  # a real client keeps the connection open
        return {"type": "http.disconnect"}  # pragma: no cover

    async def send(message: dict[str, Any]) -> None:
        nonlocal buffer
        if message["type"] != "http.response.body":
            return
        buffer += message.get("body", b"")
        while b"\n\n" in buffer:
            block, buffer = buffer.split(b"\n\n", 1)
            for line in block.decode().splitlines():
                if line.startswith("data: "):
                    updates.append(json.loads(line[6:]))
                    if len(updates) == 1 and between is not None:
                        await between()
                    if len(updates) >= want:
                        raise _StopSSEError

    with contextlib.suppress(_StopSSEError, TimeoutError):
        await asyncio.wait_for(app(scope_env, receive, send), timeout=15.0)  # type: ignore[operator]
    return updates


async def test_the_stream_ends_when_its_credential_does(store: Store) -> None:
    """ADR #453: a stream opened by a session must not outlive it. A role change revokes the
    account's sessions (as a sign-out, a password change or a reset do); the open stream stops at
    its next update instead of serving the new role's — or no — grant."""
    engine, queue, app = await authutil.make_env(store)
    await util.drive(engine, queue, util.fixture_events("fiber_cut.json", BASE))
    admin = await authutil.client_as(app, "admin")
    viewer = await authutil.client_as(app, "viewer")
    cookie = viewer.cookies.get(auth.COOKIE_NAME)
    uid = (await viewer.get("/api/me")).json()["user_id"]
    await viewer.aclose()
    assert cookie is not None
    try:

        async def demote() -> None:
            resp = await admin.post(f"/api/users/{uid}/role", json={"role": "editor"})
            assert resp.status_code == 200, resp.text

        updates = await _sse_updates(app, cookie, want=3, between=demote)
        assert len(updates) == 1, "the stream must end once its session was revoked"
    finally:
        await admin.aclose()


async def test_f30_sse_reevaluates_scope_on_every_event(store: Store) -> None:
    """A stream opened *before* a scope existed must not keep pushing unfiltered snapshots.

    The security dependency runs once, at connect time. Without per-event re-resolution a
    long-lived SSE connection would be a standing exemption from the policy — the one place a
    perimeter change could go unnoticed for as long as the browser stayed open.
    """
    engine, queue, app = await authutil.make_env(store)
    await util.drive(engine, queue, util.fixture_events("fiber_cut.json", BASE))
    admin = await authutil.client_as(app, "admin")
    viewer = await authutil.client_as(app, "viewer")
    cookie = viewer.cookies.get(auth.COOKIE_NAME)
    await viewer.aclose()
    assert cookie is not None
    try:
        entities = (await admin.get("/api/entities")).json()
        assert len(entities) > 1
        one_ip = entities[0]["ip"]
        hidden_ips = {e["ip"] for e in entities[1:]}

        async def apply_scope() -> None:
            resp = await _write_policy(
                admin, "scope", {"version": 1, "roles": {"viewer": [one_ip]}}
            )
            assert resp.status_code == 200, resp.text

        updates = await _sse_updates(app, cookie, want=2, between=apply_scope)
        assert len(updates) == 2, "expected an update before and after the policy write"
        before, after = updates
        assert len(before["graph"]["nodes"]) > len(after["graph"]["nodes"])
        blob = json.dumps(after)
        for hidden in hidden_ips:
            assert hidden not in blob, f"SSE leaked out-of-scope address {hidden}"
    finally:
        await admin.aclose()


async def test_f30_sse_ends_when_the_streaming_capability_is_revoked(store: Store) -> None:
    """Revoking `events.stream` mid-connection ends the stream, not serving a stale grant."""
    engine, queue, app = await authutil.make_env(store)
    await util.drive(engine, queue, util.fixture_events("fiber_cut.json", BASE))
    admin = await authutil.client_as(app, "admin")
    viewer = await authutil.client_as(app, "viewer")
    cookie = viewer.cookies.get(auth.COOKIE_NAME)
    await viewer.aclose()
    assert cookie is not None
    try:

        async def revoke() -> None:
            resp = await _write_policy(
                admin, "rbac", {"version": 1, "roles": {"viewer": ["self.read", "stats.read"]}}
            )
            assert resp.status_code == 200, resp.text

        # Ask for two updates; only the first can arrive, because the generator returns as soon
        # as the re-resolved capability set no longer contains `events.stream`.
        updates = await _sse_updates(app, cookie, want=2, between=revoke)
        assert len(updates) == 1, "the stream kept emitting after the capability was revoked"
    finally:
        await admin.aclose()


# --- v0.7.1 --------------------------------------------------------------------------------
#
# F34, F35 and F38 of `docs/security/SECURITY-REVIEW-0.7.1.md`. v0.7.0 built the scope filter as a
# *read* projection and called it a perimeter; these three prove the three ways that was wrong:
# the write routes were never brought inside it (F34), one of the resolver's own inputs is
# writable by the role it constrains (F35), and truncation runs before the filter so a scoped
# principal's result set is a function of traffic they cannot see (F38).


async def _two_device_estate(store: Store) -> dict[str, int]:
    """Two NEs on different /24s, each with a device row, so labels and scope have real targets.

    Returns ``{ip: ne_id}`` — **the NE, not the device** (v0.16.3, DECISIONS #281). The two ids
    coincide here for the same reason they do in production, both tables being seeded from the
    same address, and that coincidence is exactly what a test must not spend: `POST /api/labels`
    names an NE and `scope.allows_ne` is asked about an NE, so the NE is what this returns.
    `list_ne_for_scope()` joins on `ip` to avoid the same artefact.
    """
    out: dict[str, int] = {}
    async with store.lock:
        for ip in ("10.0.0.1", "192.168.50.1"):
            await store.device_id(ip, BASE)
            out[ip] = await store.ne_id(ip, BASE)
            await store.entity_level0(out[ip], ip, BASE)
        await store.commit()
    return out


async def test_f34_scope_is_enforced_on_the_editor_write_routes(store: Store) -> None:
    """The three `editor` write routes must be inside the perimeter their reads already are.

    Reproduces the v0.7.0 observation exactly: `GET /api/situations/{sid}` is a correct 404 for a
    scoped editor while `POST …/feedback`, `POST …/close` and `POST /api/labels` all return 200 on
    the very same out-of-scope resources. Three consequences — a scoped editor mutates global
    learned state for NEs they cannot see, the 200-vs-404 split is an existence oracle on exactly
    the resources F32 claims are indistinguishable, and `close` reaches into engine state for a
    situation invisible to the caller.
    """
    engine, queue, app = await authutil.make_env(store)
    await util.drive(engine, queue, util.fixture_events("fiber_cut.json", BASE))
    admin = await authutil.client_as(app, "admin")
    editor = await authutil.client_as(app, "editor")
    try:
        sid = (await admin.get("/api/situations")).json()[0]["id"]
        # The NE, which is what a label names. A graph node id is a DEVICE id (DECISIONS #281).
        device_id = (await admin.get("/api/entities")).json()[0]["id"]
        # Scope the editor to a range that matches nothing in the fixture.
        resp = await _write_policy(
            admin, "scope", {"version": 1, "roles": {"editor": ["203.0.113.0/24"]}}
        )
        assert resp.status_code == 200, resp.text

        # The read is already correct, and is the control for the three writes below.
        assert (await editor.get(f"/api/situations/{sid}")).status_code == 404
        missing = await editor.post("/api/situations/999999/feedback", json={"verdict": "confirm"})
        assert missing.status_code == 404

        feedback = await editor.post(f"/api/situations/{sid}/feedback", json={"verdict": "split"})
        assert feedback.status_code == 404, (
            "a scoped editor wrote feedback on an out-of-scope situation and moved the global "
            f"learned state: {feedback.status_code} {feedback.text}"
        )
        # Out-of-scope and nonexistent must be one code path: same status, same body.
        assert feedback.json() == missing.json()

        label = await editor.post("/api/labels", json={"kind": "ne", "id": device_id, "label": "x"})
        assert label.status_code == 404, (
            f"a scoped editor labelled an out-of-scope device: {label.status_code} {label.text}"
        )

        close = await editor.post(f"/api/situations/{sid}/close")
        assert close.status_code == 404, (
            "a scoped editor closed an out-of-scope situation and evicted it from engine state: "
            f"{close.status_code} {close.text}"
        )
    finally:
        await admin.aclose()
        await editor.aclose()


async def test_f34_an_in_scope_editor_can_still_write(store: Store) -> None:
    """The perimeter must not become a lockout: in-scope writes keep working exactly as before."""
    engine, queue, app = await authutil.make_env(store)
    await util.drive(engine, queue, util.fixture_events("fiber_cut.json", BASE))
    admin = await authutil.client_as(app, "admin")
    editor = await authutil.client_as(app, "editor")
    try:
        detail_ips = {
            alarm["device_ip"]
            for s in (await admin.get("/api/situations")).json()
            for alarm in (await admin.get(f"/api/situations/{s['id']}")).json()["alarms"]
        }
        assert detail_ips
        # Scope the editor to every address in the fixture: a restricted scope that still covers
        # everything must behave exactly like no scope at all for writes.
        await _write_policy(admin, "scope", {"version": 1, "roles": {"editor": sorted(detail_ips)}})
        sid = (await admin.get("/api/situations")).json()[0]["id"]
        # The NE, which is what a label names. A graph node id is a DEVICE id (DECISIONS #281).
        device_id = (await admin.get("/api/entities")).json()[0]["id"]
        assert (
            await editor.post(f"/api/situations/{sid}/feedback", json={"verdict": "confirm"})
        ).status_code == 200
        assert (
            await editor.post("/api/labels", json={"kind": "ne", "id": device_id, "label": "y"})
        ).status_code == 200
        assert (await editor.post(f"/api/situations/{sid}/close")).status_code == 200
    finally:
        await admin.aclose()
        await editor.aclose()


async def test_f35_an_editor_cannot_widen_their_own_scope_with_a_label(store: Store) -> None:
    """**The release.** Authorization must never read data the constrained party can write.

    `shaping._matches()` resolves a glob selector against the operator label, and the operator
    label is written by `POST /api/labels`, an `editor` route. So the scoped role controls an input
    to the scope decision — a presentation control turned into self-service escalation.
    """
    _engine, _queue, app = await authutil.make_env(store)
    devices = await _two_device_estate(store)
    admin = await authutil.client_as(app, "admin")
    editor = await authutil.client_as(app, "editor")
    try:
        assert (
            await admin.post(
                "/api/labels",
                json={"kind": "ne", "id": devices["10.0.0.1"], "label": "core-1"},
            )
        ).status_code == 200
        # Stored **directly**, because since v0.7.1 the API rejects a label glob at write time
        # (it can never match an address). This is therefore the exact upgrade case: a policy
        # written under v0.7.0, already in the database, being resolved by v0.7.1.
        await _store_policy_directly(
            store, "scope", {"version": 1, "roles": {"editor": ["core-*"]}}
        )

        before = (await editor.get("/api/me")).json()["scope"]

        # The escalation: label the NE the editor may NOT see so it matches the in-scope glob.
        await editor.post(
            "/api/labels",
            json={"kind": "ne", "id": devices["192.168.50.1"], "label": "core-pwned"},
        )

        after = (await editor.get("/api/me")).json()["scope"]
        assert after == before, (
            f"an editor changed their own visibility scope by writing a label: {before} -> {after}"
        )
        nodes = {n["ip"] for n in (await editor.get("/api/graph")).json()["nodes"]}
        assert "192.168.50.0/24" not in nodes and "192.168.50.1" not in nodes, nodes
        # And the behaviour change itself: a label glob now selects nothing at all, rather than
        # selecting whatever the constrained role most recently chose to call itself.
        # ADR #508: the planes are reported too — a scope that reaches no element reaches no
        # customer's NOC either.
        assert after == {
            "scoped": True,
            "ne_count": 0,
            "planes": {"broker": True, "noc": False},
        }, after
    finally:
        await admin.aclose()
        await editor.aclose()


async def test_f35_a_label_glob_selector_is_rejected_at_write_time(store: Store) -> None:
    """The migration aid: an admin writing a v0.7.0-style label glob is told at write time.

    The check is **static** — a selector whose literal characters cannot appear in an address can
    match nothing now or ever. A forward-looking CIDR covering a range with no devices yet is
    explicitly *not* an error, because selectors resolve against the live inventory on every
    request precisely so that a later-discovered NE is covered (DECISIONS #57, #66).
    """
    _engine, _queue, app = await authutil.make_env(store)
    await _two_device_estate(store)
    admin = await authutil.client_as(app, "admin")
    try:
        for dead in ("core-*", "POP-SUL", "site-a-?"):
            resp = await _write_policy(admin, "scope", {"version": 1, "roles": {"editor": [dead]}})
            assert resp.status_code == 400, (dead, resp.status_code)
            assert "can never match" in resp.text and "MIGRATION.md" in resp.text
        # Still-valid forms, including a CIDR and a glob matching nothing *yet*.
        for live in ("203.0.113.0/24", "10.0.0.1", "ne:1", "10.0.*", "172.16.*"):
            resp = await _write_policy(admin, "scope", {"version": 1, "roles": {"editor": [live]}})
            assert resp.status_code == 200, (live, resp.status_code, resp.text)
    finally:
        await admin.aclose()


async def test_f35_a_colliding_label_does_not_leak_an_out_of_scope_timeline(store: Store) -> None:
    """The cheaper variant, needing no glob: labels are not unique and the timeline filters on
    the rendered display string (`COALESCE(label, ip)`) rather than on NE identity.

    An editor who copies an in-scope NE's label onto an out-of-scope NE inherits that NE's alarm
    timing and classes. A display string must never be an authorization key.
    """
    engine, queue, app = await authutil.make_env(store)
    devices = await _two_device_estate(store)
    await util.drive(
        engine,
        queue,
        [util.event(device=ip, ts=BASE + i) for i, ip in enumerate(sorted(devices), start=1)],
    )
    admin = await authutil.client_as(app, "admin")
    editor = await authutil.client_as(app, "editor")
    try:
        await admin.post(
            "/api/labels", json={"kind": "ne", "id": devices["10.0.0.1"], "label": "POP-SUL"}
        )
        await _write_policy(admin, "scope", {"version": 1, "roles": {"editor": ["10.0.0.0/24"]}})
        before = len((await editor.get("/api/timeline")).json()["marks"])
        assert before >= 1, "need at least one in-scope mark for this to mean anything"

        # Collide: give the out-of-scope NE the in-scope NE's display string.
        await editor.post(
            "/api/labels",
            json={"kind": "ne", "id": devices["192.168.50.1"], "label": "POP-SUL"},
        )

        after = len((await editor.get("/api/timeline")).json()["marks"])
        assert after == before, (
            f"a colliding label leaked an out-of-scope NE's timeline: {before} -> {after} marks"
        )
    finally:
        await admin.aclose()
        await editor.aclose()


async def test_f35_scope_selectors_never_read_operator_writable_data(store: Store) -> None:
    """The invariant, asserted over the resolver itself rather than through the API.

    `visible_nes()` may resolve a selector against NE **identity** and NE **address** only. The
    operator label is writable by `editor` — the very role scoping constrains — so it may not be
    an input. This is the structural statement that survives a future second write path to
    `label`, which is why it is asserted here and not only at the HTTP layer.
    """
    policy = shaping.parse_scope_policy(json.dumps({"version": 1, "roles": {"editor": ["core-*"]}}))
    nes = [
        {"id": 1, "ip": "10.0.0.1", "label": "core-1"},
        {"id": 2, "ip": "192.168.50.1", "label": "core-pwned"},
    ]
    scope = shaping.visible_nes("editor", "user:2", policy, nes)
    assert scope.ne_ids == frozenset(), (
        "a label-matching glob selected NEs: the label is editor-writable and must not reach the "
        f"scope decision (selected {sorted(scope.ne_ids)})"
    )
    # And the same inventory with the labels stripped must resolve identically — proof that the
    # label contributes nothing at all, rather than merely not mattering for this one selector.
    unlabelled = [{**ne, "label": None} for ne in nes]
    assert shaping.visible_nes("editor", "user:2", policy, unlabelled).ne_ids == scope.ne_ids
    # The forms that survive are identity and address.
    for selector, expected in (
        ("ne:2", {2}),
        ("10.0.0.1", {1}),
        ("192.168.50.0/24", {2}),
        ("10.0.*", {1}),
    ):
        doc = shaping.parse_scope_policy(
            json.dumps({"version": 1, "roles": {"editor": [selector]}})
        )
        got = shaping.visible_nes("editor", "user:2", doc, nes).ne_ids
        assert got == frozenset(expected), f"selector {selector!r} -> {sorted(got)}"


async def test_f38_truncation_is_applied_after_the_scope_filter(store: Store) -> None:
    """`LIMIT` must bound the **filtered** set, never the global one.

    Two defects in one. Operationally, a scoped viewer's own open incidents vanish from their list
    when a noisy neighbour they cannot see is busy — in a NOC that is worse than a disclosure.
    For security, the returned count varies with out-of-scope volume, which is precisely the
    aggregate oracle F32 claims is closed.
    """
    engine, queue, app = await authutil.make_env(store)
    await _two_device_estate(store)
    admin = await authutil.client_as(app, "admin")
    viewer = await authutil.client_as(app, "viewer")
    try:
        await _write_policy(admin, "scope", {"version": 1, "roles": {"viewer": ["10.0.0.0/24"]}})
        # One in-scope situation, raised first so it sorts oldest by `updated_at`.
        await util.drive(engine, queue, [util.event(device="10.0.0.1", ts=BASE + 1)])
        own = len((await viewer.get("/api/situations?limit=2")).json())
        assert own >= 1, "the viewer must be able to see their own situation to begin with"

        # Now out-of-scope traffic the viewer writes nothing to and cannot see.
        await util.drive(
            engine,
            queue,
            [
                util.event(device="192.168.50.1", trap_oid=oid, ts=BASE + 100 + i)
                for i, oid in enumerate((util.CIENA_TRAP, util.HUAWEI_TRAP), start=1)
            ],
        )
        after = (await viewer.get("/api/situations?limit=2")).json()
        assert len(after) == own, (
            f"out-of-scope volume changed a scoped viewer's own result set: {own} -> {len(after)} "
            "situations at limit=2 (global truncation ran before the scope filter)"
        )

        marks_admin = (await admin.get("/api/timeline?limit=2")).json()["marks"]
        marks_viewer = (await viewer.get("/api/timeline?limit=2")).json()["marks"]
        assert marks_admin, "the admin must see the estate's marks"
        assert marks_viewer, (
            "a scoped viewer received zero timeline marks because the global LIMIT consumed them "
            "all before the scope filter ran"
        )
    finally:
        await admin.aclose()
        await viewer.aclose()


#: What `GET /api/situations` adds to a store row and no scope decision touches (v0.16.2,
#: DECISIONS #274). Named here rather than tolerated by a loose comparison: F38's parity claim is
#: that the **unscoped** path is untouched, and a comparison that ignored unknown keys would keep
#: passing while the route quietly grew a scoped one.
#:
#: **v0.21.0 adds `maintenance`** (IV.3). Like `stale` it is derived from the clock — which windows
#: are in force *now* — and like `stale` it is computed for every row on both the unscoped and the
#: scoped path, so it does not weaken F38's parity claim. What it carries is `window_markers`'
#: output and nothing of the route's own, and that query is scoped in its WHERE clause, so a
#: scoped viewer's marker set can only shrink relative to an admin's, never name an element they
#: could not otherwise see.
#:
#: **ADR #476 adds `root_class`, `device_label` and `root_port`**: the probable root a list row
#: names, read from the row's own `root_alarm_id` on both paths, and None where the root's element
#: is outside the reader's scope — so, like the other two, the scoped answer can only say less.
ROUTE_DERIVED_KEYS = {"stale", "maintenance", "root_class", "device_label", "root_port"}


async def test_f38_the_unrestricted_result_set_is_unchanged(store: Store) -> None:
    """The parity half of F38: filtering moves into SQL, so the unscoped path must be untouched."""
    engine, queue, app = await authutil.make_env(store)
    await util.drive(engine, queue, util.fixture_events("fiber_cut.json", BASE))
    admin = await authutil.client_as(app, "admin")
    try:
        async with store.lock:
            direct = await store.list_situations(None, 500)
            open_only = await store.list_situations("open", 500)
            marks = await store.timeline_marks(1000)
        served = (await admin.get("/api/situations?limit=500")).json()
        # The route derives `stale` from the clock and the one idle predicate; every other key is
        # the store's row, unchanged. Asserted as an exact key difference so a second derived
        # field cannot arrive unnoticed.
        assert [set(r) - set(d) for r, d in zip(served, direct, strict=True)] == [
            ROUTE_DERIVED_KEYS for _ in direct
        ]
        assert direct == [
            {k: v for k, v in row.items() if k not in ROUTE_DERIVED_KEYS} for row in served
        ]
        assert [r["id"] for r in open_only] == [
            r["id"] for r in (await admin.get("/api/situations?status=open&limit=500")).json()
        ]
        assert marks == (await admin.get("/api/timeline?limit=1000")).json()["marks"]
    finally:
        await admin.aclose()


# --- v0.7.1: the perimeter tests that fail for the NEXT route, not just these three ---------
#
# These two are the point of the release. The three handler fixes protect three routes; these
# protect every route that will ever be added, and every input the resolver will ever read.


def test_f34_every_mutating_route_below_admin_resolves_scope() -> None:
    """**Generated from `ROUTE_PERMISSIONS`**, so it cannot drift from the map it checks.

    Every route whose method is not `GET` and whose capability is below `admin` must resolve scope,
    because such a route can be called by a principal the scope policy constrains. Admin-only
    routes are exempt for one reason and one reason only: **admin is never scoped** (DECISIONS
    #58) — so if that ever changes, this test's premise changes with it.

    The exemption list is deliberately tiny, explicit and justified: a route acting on the caller's
    **own session or account** references no network element, so there is nothing to scope. A route
    added in a future release is NOT on this list, so it fails here until it is inside the
    perimeter or is consciously added with a reason.
    """
    source = apisource.api_source()
    # `POST /api/logout` and `POST /api/password` act on the caller's own session and account.
    # Neither carries an NE reference, and neither can name another principal's resource.
    session_only = {("POST", "/api/logout"), ("POST", "/api/password")}
    # v0.22.0: a warning snooze is the caller's own row — keyed on their user id and the text of a
    # warning about the appliance itself — and the catalogue writes name a trap TYPE by OID, never
    # an element: there is no network element in any of them for a scope to narrow (ADR #385, #387).
    # ADR #518: marking one's own mentions read changes rows keyed on the caller's user id.
    session_only |= {
        ("POST", "/api/me/mentions/read"),
        ("POST", "/api/notices/snooze"),
        ("DELETE", "/api/notices/snooze/{digest}"),
        ("POST", "/api/catalogue/rules"),
        ("DELETE", "/api/catalogue/rules/{rule_id}"),
        ("POST", "/api/catalogue/import"),
        ("DELETE", "/api/catalogue/imported"),
    }
    # v0.25.0: your own display name and photo are rows of your own account (ADR #401, #402).
    session_only |= {
        ("POST", "/api/me/avatar"),
        ("DELETE", "/api/me/avatar"),
        ("POST", "/api/me/profile"),
    }
    # ADR #482: your own recovery codes and authenticator are your own account's sign-in.
    session_only |= {("POST", "/api/me/recovery-codes"), ("POST", "/api/me/two-factor/reset")}
    # v0.26.0: the kill switch turns every autonomy grade off for the whole appliance. It names no
    # element and reveals nothing; withholding it from a scoped editor would leave autonomy running
    # on elements that editor is watching (ADR #412).
    session_only |= {("POST", "/api/autonomy/stop")}
    # The NOC plane's vault (ADRs #454-#458) is custodian-gated, not scope-gated: a credential
    # names a management address rather than an inventoried element, and its gate is the custodian
    # list (people an admin named), a step-up for every read or change of a secret, and — for a
    # lease — the agent grant and the credential's own switch. `tests/api/noc/test_noc_vault.py`
    # drives each of those refusals; `noc_map.py` states the posture beside every route.
    # Cases (ADRs #459-#461) are the exception inside the NOC plane: a case is its situation,
    # worked, and is scoped exactly as the situation is — so they are checked like every other.
    # `/api/noc/people` lists accounts, not elements: there is no element in it to scope.
    session_only |= {
        route
        for route in rbac.ROUTE_PERMISSIONS
        if route[1].startswith("/api/noc/") and not route[1].startswith("/api/noc/cases")
    }
    # ADR #466: the MCP endpoint is a door, not an act: every tool behind it is a route called in
    # process with the caller's own credentials, which resolves its own scope (the case routes
    # above, among them). The door itself names no network element.
    session_only |= {("POST", "/api/mcp")}
    # ADR #510: a Microsoft sign-in for a mailbox — an account at Microsoft, held in memory for the
    # person who started it. It names no network element and stores nothing; the routes that save
    # what it signed in are scoped (a customer's) or the appliance's own settings (admin).
    session_only |= {("POST", "/api/mail/oauth/start"), ("POST", "/api/mail/oauth/poll")}
    # ADR #573: the caller confirming, at their identity provider, that they are still there, and
    # the page that waits for the answer. Both name the caller's own session and nothing else.
    session_only |= {("POST", "/api/me/sso/confirm"), ("POST", "/api/me/sso/flow")}
    # The four spellings of *"this handler resolved the caller's visibility"*. The first is the
    # literal every route wrote until v0.21.0; the other three are `WindowAccess`'s, and
    # `test_every_indirect_scope_call_really_resolves_the_scope` reads their source so that
    # accepting a name here is not accepting a word.
    scope_calls = (
        "scope_for(principal)",
        "scope_ne_ids(principal)",
        "permitted_targets(",
        "visible_or_404(",
        # ADR #602: a case's files, read and written behind one check (`api/cases/case_files.py`).
        "case_in_scope(ctx, sid, principal)",
        "file_of(ctx, sid, file_id, request, principal)",
    )
    handlers = {
        ("POST", "/api/situations/{sid}/feedback"): "async def feedback(",
        ("POST", "/api/labels"): "async def set_label(",
        # v0.16.3: withdrawing a declaration names the same NE making one names, so
        # it is inside the same perimeter for the same reason (DECISIONS #284).
        ("DELETE", "/api/labels/{kind}/{target_id}"): "async def clear_label(",
        ("POST", "/api/situations/{sid}/close"): "async def close_situation(",
        # v0.16.0: the five operator gestures. All five name a network element and all five
        # are below `admin`, so all five are inside the perimeter F34 established — and the
        # first two name **two** situations each, which is why they check twice.
        ("POST", "/api/situations/{sid}/move"): "async def move_alarm(",
        ("POST", "/api/situations/{sid}/merge"): "async def merge_situations(",
        ("POST", "/api/situations/{sid}/split"): "async def split_situation(",
        # v0.27.0 (ADR #428): accepting a proposal is a merge and rejecting one is the same power
        # over the same two situations; both are scope-checked, twice, like a merge.
        ("POST", "/api/situations/{sid}/proposal"): "async def answer_proposal(",
        ("POST", "/api/situations/{sid}/name"): "async def name_situation(",
        ("POST", "/api/alarms/{aid}/clear"): "async def clear_alarm(",
        # v0.16.5: the bulk form, and it is inside the perimeter twice over (DECISIONS #301). It
        # calls `scope_for` like every route here, and its whole working set is then DERIVED from
        # what that scope permits — `situation_members` minus `hidden_member_ids` — rather than
        # taken from the request body, which is what keeps it from being an existence oracle.
        ("POST", "/api/alarms/clear"): "async def clear_alarms(",
        # v0.16.2: the bare promotion. It writes one column and asserts nothing, and it is inside
        # the perimeter for exactly the reason every other one is — it names a situation, and its
        # capability is below `admin` (DECISIONS #273).
        ("POST", "/api/situations/{sid}/promote"): "async def promote_situation(",
        # v0.21.0: the maintenance-window writes. Every one names network elements and every one
        # is below `admin`, so every one is inside F34's perimeter — and each reaches the scope
        # through `WindowAccess` rather than calling `scope_for` in its own body, which is why
        # `scope_calls` below names three spellings rather than one. `WindowAccess` is a single
        # object built once per `register()`; nine handlers threading the same three dependencies
        # is how the one that forgot would have been the one that answered without checking.
        ("POST", "/api/maintenance-windows"): "async def create_window(",
        ("POST", "/api/maintenance-windows/{wid}"): "async def update_window(",
        ("POST", "/api/maintenance-windows/preview"): "async def preview_window(",
        ("POST", "/api/maintenance-windows/{wid}/confirm"): "async def confirm_window(",
        ("POST", "/api/maintenance-windows/{wid}/cancel"): "async def cancel_window(",
        ("POST", "/api/maintenance-windows/{wid}/end"): "async def end_window(",
        ("POST", "/api/maintenance-windows/{wid}/extend"): "async def extend_window(",
        # v0.22.0: the "outlived a window" acknowledgement names one alarm, hence one element.
        ("POST", "/api/alarms/{aid}/outlived/ack"): "async def acknowledge_outlived(",
        # v0.26.0: an operator's severity for a situation names a situation, hence its elements.
        ("POST", "/api/situations/{sid}/severity"): "async def situation_severity(",
        # ADRs #459-#461: a case is its situation, worked; every act on it names the situation,
        # and resolving one closes it — inside the perimeter for every reason the gestures are.
        ("POST", "/api/noc/cases/{sid}"): "async def update_case(",
        ("POST", "/api/noc/cases/{sid}/open"): "async def open_case(",
        ("POST", "/api/noc/cases/{sid}/take"): "async def take_case(",
        ("POST", "/api/noc/cases/{sid}/release"): "async def release_case(",
        ("POST", "/api/noc/cases/{sid}/status"): "async def set_status(",
        ("POST", "/api/noc/cases/{sid}/resolve"): "async def resolve_case(",
        ("POST", "/api/noc/cases/{sid}/feed"): "async def post_to_case(",
        # ADR #478: sending the customer update names one case, scoped as every case act is.
        ("POST", "/api/noc/cases/{sid}/customer-update"): "async def send_update(",
        # ADR #500: an email written from one case, scoped as every case act is.
        ("POST", "/api/noc/cases/{sid}/email"): "async def send_email(",
        # ADR #467: routing and escalating a case, scoped as every case act is.
        ("POST", "/api/noc/cases/{sid}/assign"): "async def assign_case(",
        ("POST", "/api/noc/cases/{sid}/escalate"): "async def escalate_case(",
        # ADR #583: a plugin of the case's own customer, used on it.
        ("POST", "/api/noc/cases/{sid}/plugins"): "async def use_plugin(",
        # ADR #584: the case's ticket in its customer's own desk.
        ("POST", "/api/noc/cases/{sid}/tickets"): "async def case_ticket(",
        # ADR #602: a file put in a case, or taken out of it.
        ("POST", "/api/noc/cases/{sid}/files"): "async def attach(",
        ("POST", "/api/noc/cases/{sid}/files/{file_id}/remove"): "async def remove(",
    }
    unprotected: list[str] = []
    for (method, path), capability in sorted(rbac.ROUTE_PERMISSIONS.items()):
        if method == "GET" or rbac.PERMISSIONS[capability] == "admin":
            continue
        if (method, path) in session_only:
            continue
        anchor = handlers.get((method, path))
        if anchor is None:
            unprotected.append(
                f"{method} {path} ({capability}) is a mutating route below admin with no entry in "
                "this test: add it to `handlers` with its scope check, or to `session_only` with a "
                "reason why it references no network element"
            )
            continue
        start = source.index(anchor)
        body = source[start : source.index("\n    @route.", start + 1)]
        if not any(call in body for call in scope_calls):
            unprotected.append(
                f"{method} {path} ({capability}) resolves no scope: it calls none of "
                f"{sorted(scope_calls)}"
            )
    assert not unprotected, "routes outside the write perimeter:\n" + "\n".join(unprotected)


def test_every_indirect_scope_call_really_resolves_the_scope() -> None:
    """**The control for the widening above** (v0.21.0), and the reason it is not a hole.

    `scope_calls` accepts three `WindowAccess` methods in place of a literal `scope_for(principal)`.
    A test that accepted a *name* would pass on a method that had quietly stopped resolving
    anything — so this reads those methods' own source and asserts each reaches `scope_for`.

    Without it, the previous test degrades from *"this handler resolves the caller's scope"* to
    *"this handler mentions a word"*, which is the shape of guard F35 was about.

    **One level of indirection is allowed and it is enumerated here.** v0.21.1 lifted the scope
    half of `visible_or_404` into :meth:`WindowAccess.in_scope`, because the idempotency replay in
    `create_window` needed to ask the same question and was not asking it (F152) — so a method may
    reach `scope_for` through another method **on this class whose own source this test reads**.
    That is the whole allowance: a call to anything else still fails, which is what stops this
    from becoming the name-matching guard it exists to replace.
    """
    import inspect

    from netcorenoc.api.network.mw_shape import WindowAccess

    #: Methods that must resolve a scope directly. Anything they may delegate to is a key below.
    resolvers = {"scope_ne_ids", "permitted_targets", "in_scope"}
    delegates = {"visible_or_404": "self.in_scope("}
    for name in sorted(resolvers):
        source = inspect.getsource(getattr(WindowAccess, name))
        assert "self.scope_for(" in source or "self.scope_ne_ids(" in source, (
            f"WindowAccess.{name} no longer resolves a scope, so every maintenance-window write "
            "that relies on it is outside the write perimeter while still passing F34"
        )
    for name, call in delegates.items():
        source = inspect.getsource(getattr(WindowAccess, name))
        assert call in source, (
            f"WindowAccess.{name} no longer reaches {call.rstrip('(')}, so the scope check it is "
            "trusted for has gone missing behind a name this test still accepts"
        )
        assert call.removeprefix("self.").rstrip("(") in resolvers, (
            f"{name} delegates to a method this test does not read the source of"
        )
    # ADR #602: the two a case's files are reached through, held to the same rule.
    from netcorenoc.api.cases import case_files

    source = inspect.getsource(case_files.case_in_scope)
    assert "scope_for(principal)" in source and "situation_in_scope(sid, scope)" in source
    assert "case_in_scope(ctx, sid, principal)" in inspect.getsource(case_files.file_of)


def test_f35_no_resolver_input_is_writable_by_a_scopable_role() -> None:
    """The release's central invariant, asserted over the resolver's **signature and inputs**.

    `visible_nes()` may read only values that a scopable role (viewer, editor) cannot write. The
    NE inventory it consumes comes from `store.list_ne_for_scope()`, so that query's projection is
    the thing under test: every column it selects must be engine-written.

    v0.7.0 selected `label`, which `POST /api/labels` writes at `editor` level — that was F35. A
    future change that re-adds it, or adds any other operator-writable column, fails here.
    """
    import inspect

    projection = inspect.getsource(Store.list_ne_for_scope)
    forbidden = ("label", "note", "comment", "tag", "description")
    offending = [
        word for word in forbidden if f"l.{word}" in projection or f" {word}," in projection
    ]
    assert not offending, (
        f"list_ne_for_scope() selects operator-writable column(s) {offending}: the scope decision "
        "must read NE identity and address only (F35, DECISIONS #66)"
    )
    assert "FROM ne n" in projection and "JOIN label" not in projection

    # And the resolver itself: no label, however supplied, may change the answer.
    policy = shaping.parse_scope_policy(
        json.dumps({"version": 1, "roles": {"editor": ["core-*", "10.0.0.0/24", "ne:3"]}})
    )
    hostile = [
        {"id": 1, "ip": "10.0.0.1", "label": "core-1"},
        {"id": 2, "ip": "192.168.50.1", "label": "core-pwned"},
        {"id": 3, "ip": "172.16.0.1", "label": "core-anything"},
    ]
    stripped = [{k: (None if k == "label" else v) for k, v in ne.items()} for ne in hostile]
    with_labels = shaping.visible_nes("editor", "user:2", policy, hostile)
    without_labels = shaping.visible_nes("editor", "user:2", policy, stripped)
    assert with_labels == without_labels, (
        "the operator label changed the resolved scope: "
        f"{sorted(with_labels.ne_ids)} with labels vs {sorted(without_labels.ne_ids)} without"
    )
    # Only the address CIDR and the explicit id selected anything.
    assert with_labels.ne_ids == frozenset({1, 3}), sorted(with_labels.ne_ids)


def test_f35_the_scopable_roles_are_exactly_viewer_and_editor() -> None:
    """The premise of the two tests above, pinned so a new role cannot silently escape them."""
    scopable = {role for role in rbac.ROLE_RANK if shaping.is_scopable(role)}
    assert scopable == {"viewer", "editor"}, scopable


def test_f39_every_mutating_handler_uses_the_transaction_helper() -> None:
    """No mutating handler may take `store.lock` directly and commit by hand (F39).

    The discipline is only a discipline if it is the *only* way to write. A handler that reverts to
    `async with store.lock: … await store.commit()` is one that will not roll back when it raises,
    which is exactly the defect. `resolve_identity`, the security dependency's denial audit, the
    governance-fallback flush, and the deliberate commit-before-raise branches of `login` and
    `change_password` are the named exceptions — each commits an audit row that must survive a
    failed request.
    """
    source = apisource.api_source()
    assert "async def write_txn(" in source, "the transaction helper is gone"
    assert "await self._store.rollback()" in source, "api.py must roll back on a failed write"
    # Every handler decorated as a mutation must reach write_txn().
    for decorator in ('@route.post("', '@route.delete("'):
        for start in _all_indices(source, decorator):
            head = source[start : start + 400]
            route = head.split('"')[1]
            if route in ("/api/login",):
                continue  # multi-branch: commits each audited outcome explicitly, then raises
            body = source[start : source.index("\n    @route.", start + 1)]
            if route == "/api/maintenance-windows/preview":
                # **A POST that writes nothing** (v0.21.0). It is the dry run Part III asks for —
                # *"how many devices and how many active alarms would this affect?"* — and it is a
                # POST only because the thing being previewed is a request body. Wrapping a read
                # in the transaction helper would say a write happened here.
                #
                # The exception is not taken on trust: this reads the handler and fails the moment
                # it gains one, which is what keeps the carve-out from becoming a hole.
                assert not any(
                    write in body
                    for write in ("INSERT", "UPDATE ", "DELETE ", "audit_row(", "commit()")
                ), "the preview route started writing; it needs write_txn() after all"
                continue
            if route in ("/api/noc/playbooks/check", "/api/brokers/{broker_id}/syslog/try"):
                # ADR #606: so is a syslog message, against the lines already kept.
                # ADR #533: a draft routine checked exactly as a write would check it, and nothing
                # stored — a POST only because the draft is a body. Held to the preview's rule.
                assert not any(
                    write in body
                    for write in ("INSERT", "UPDATE ", "DELETE ", "audit_row(", "commit()")
                ), "the check route started writing; it needs write_txn() after all"
                continue
            if route in ("/api/mail/oauth/start", "/api/mail/oauth/poll"):
                # ADR #510: a sign-in held in memory for the person who started it; nothing is
                # stored until the settings that use it are saved, by routes that take the helper.
                # Read up to the end of its module, and fail the moment it starts writing.
                own = body.split("\n\n\n", 1)[0]
                assert not any(
                    write in own
                    for write in ("INSERT", "UPDATE ", "DELETE ", "audit_row(", "commit()")
                ), "the sign-in route started writing; it needs write_txn() after all"
                continue
            if route == "/api/me/sso/flow":
                # ADR #573: how a confirmation at the provider went. A read, and a POST only so
                # that the window's handle is in no address and no log. Held to the preview's rule.
                assert not any(
                    write in body
                    for write in ("INSERT", "UPDATE ", "DELETE ", "audit_row(", "commit()")
                ), "the waiting route started writing; it needs write_txn() after all"
                continue
            # `/api/rbac` and `/api/scope` delegate to `_write_policy`, the single write path for
            # both policy kinds, which takes the helper once on their behalf.
            # ADR #570: a sign-in, a confirmation and a test begin in one place, `sso_flow.begin`.
            reaches = any(
                call in body for call in ("write_txn()", "await _write_policy(", "sso_flow.begin(")
            )
            assert reaches, f"{route} mutates without the transaction helper"
    assert "async def _write_policy(" in source
    delegated = source[source.index("async def _write_policy(") :][:2000]
    assert "write_txn()" in delegated, "the shared policy write path lost the transaction helper"
    begun = source[source.index("async def begin(") :][:2000]
    assert "write_txn()" in begun, "a sign-in at the provider begins without the transaction helper"


def _all_indices(text: str, needle: str) -> list[int]:
    out: list[int] = []
    i = text.find(needle)
    while i != -1:
        out.append(i)
        i = text.find(needle, i + 1)
    return out


async def test_f38_the_large_scope_fallback_agrees_with_the_bound_path(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Above `MAX_SCOPE_PARAMS` the scoped reads filter in Python instead of binding ids.

    That branch exists so a very large in-scope estate degrades in *speed* rather than in
    *correctness* — truncating the bound id list would silently answer a different question. It is
    therefore only defensible if it returns exactly what the bound path returns, which is what this
    asserts, with the cap lowered so the branch is reachable in a test.
    """
    engine, queue, _app = await authutil.make_env(store)
    devices = await _two_device_estate(store)
    await util.drive(
        engine,
        queue,
        [
            util.event(device=ip, trap_oid=oid, ts=BASE + i)
            for i, (ip, oid) in enumerate(
                [
                    ("10.0.0.1", util.CIENA_TRAP),
                    ("192.168.50.1", util.CIENA_TRAP),
                    ("10.0.0.1", util.HUAWEI_TRAP),
                ],
                start=1,
            )
        ],
    )
    assert len(devices) == 2
    scope_ids = frozenset({1})
    async with store.lock:
        bound_sits = await store.list_situations(None, 50, scope_ids)
        bound_open = await store.list_situations("open", 50, scope_ids)
        bound_marks = await store.timeline_marks(50, scope_ids)
        monkeypatch.setattr("netcorenoc.store.situations.read_models.MAX_SCOPE_PARAMS", 0)
        fallback_sits = await store.list_situations(None, 50, scope_ids)
        fallback_open = await store.list_situations("open", 50, scope_ids)
        fallback_marks = await store.timeline_marks(50, scope_ids)
    assert bound_marks, "the fixture must produce in-scope marks for this to mean anything"
    assert fallback_sits == bound_sits
    assert fallback_open == bound_open
    assert fallback_marks == bound_marks
    # And the fallback still honours the limit over the *filtered* set, which is the F38 property.
    async with store.lock:
        assert len(await store.list_situations(None, 1, scope_ids)) <= 1


async def test_f38_an_empty_scope_reads_nothing_without_a_query(store: Store) -> None:
    """`ne_ids` empty means "exactly nothing" (DECISIONS #63) and is answered without a query."""
    engine, queue, _app = await authutil.make_env(store)
    await _two_device_estate(store)
    await util.drive(engine, queue, [util.event(device="10.0.0.1", ts=BASE + 1)])
    async with store.lock:
        assert await store.list_situations(None, 50, frozenset()) == []
        assert await store.timeline_marks(50, frozenset()) == []
        # …and the unrestricted path still sees them, so this is a filter and not an empty table.
        assert await store.list_situations(None, 50) != []
        assert await store.timeline_marks(50) != []

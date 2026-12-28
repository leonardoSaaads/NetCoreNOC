# Vulture dead-code allowlist (the CI dead-code gate: `make deadcode`).
# These names are referenced in ways vulture's static scan of the runtime package cannot
# see: FastAPI route handlers (registered via decorators), dataclass fields read via
# asdict(), framework-override methods/attributes, the retained v0.2.0 device_affinity
# shim, and methods exercised only from the test suite. Regenerate with:
#   python -m vulture netcorenoc --make-whitelist > vulture_allowlist.py

_.capture_signals  # unused method (netcorenoc/api/models/__init__.py)
# A pydantic `@field_validator`: pydantic calls it by decorator registration, never by
# name, so a static scan cannot see the call site. v0.15.2, F75.
_._parses  # unused method (netcorenoc/api/models/__init__.py)
_._kpi  # pydantic `model_validator`: called by pydantic, never by name (ADR #451)
security_headers  # unused function (netcorenoc/api/core/perimeter.py)
healthz  # unused function (netcorenoc/api/routes_static.py)
readyz  # unused function (netcorenoc/api/routes_static.py)
_.status_code  # unused attribute (netcorenoc/api/routes_static.py)
login  # unused function (netcorenoc/api/routes_auth.py)
logout  # unused function (netcorenoc/api/routes_auth.py)
me  # unused function (netcorenoc/api/routes_auth.py)
change_password  # unused function (netcorenoc/api/routes_auth.py)
graph  # unused function (netcorenoc/api/routes_read.py)
classes  # unused function (netcorenoc/api/routes_read.py)
situations  # unused function (netcorenoc/api/routes_read.py)
situation  # unused function (netcorenoc/api/routes_read.py)
timeline  # unused function (netcorenoc/api/routes_read.py)
entities  # unused function (netcorenoc/api/routes_read.py)
entity_detail  # unused function (netcorenoc/api/routes_read.py)
state_clears  # unused function (netcorenoc/api/routes_read.py)
feedback  # unused function (netcorenoc/api/routes_operate.py)
change_role  # unused function (netcorenoc/api/routes_admin.py)
get_config  # unused function (netcorenoc/api/routes_admin.py)
set_config  # unused function (netcorenoc/api/routes_admin.py)
read_quarantine  # unused function (netcorenoc/api/routes_audit.py)
read_audit  # unused function (netcorenoc/api/routes_audit.py)
export_audit  # unused function (netcorenoc/api/routes_audit.py)
events  # unused function (netcorenoc/api/routes_events.py)
varbind_name  # unused function (netcorenoc/known_oids.py:195)
_.device_affinity  # unused method (netcorenoc/learn.py:336)
_.msg  # unused attribute (netcorenoc/logsetup.py:37)
_.format  # unused method (netcorenoc/logsetup.py:53)
_.handlers  # unused attribute (netcorenoc/logsetup.py:76)
_.processed  # unused attribute (netcorenoc/main.py:225)
_.processed  # unused attribute (netcorenoc/main.py:368)
_.should_exit  # unused attribute (netcorenoc/main.py:907)
PUBLIC_ROUTES  # unused variable (netcorenoc/rbac.py:79)
received  # unused variable (netcorenoc/receiver.py:51)
accepted  # unused variable (netcorenoc/receiver.py:52)
denied  # unused variable (netcorenoc/receiver.py:53)
quarantined  # unused variable (netcorenoc/receiver.py:54)
_.datagram_received  # unused method (netcorenoc/receiver.py:299)
_.received  # unused attribute (netcorenoc/receiver.py:301)
_.denied  # unused attribute (netcorenoc/receiver.py:303)
_.accepted  # unused attribute (netcorenoc/receiver.py:308)
_.quarantined  # unused attribute (netcorenoc/receiver.py:311)
_.entity_count_for_ne  # unused method (netcorenoc/store.py:627)
_.set_must_change_password  # unused method (netcorenoc/store.py:852)
_.best_promotable  # unused method (netcorenoc/varbind_profile.py:345)

# v0.6.0 — the scoring seam. FastAPI route handlers (registered by decorator, never called by
# name) and the reserved/read-by-scorer LinkFeatures fields. The reserved slots are deliberately
# unread in v0.6.0: they exist so v0.7/v0.8 features are a minor contract bump rather than a
# breaking change (DECISIONS #49), and `tests/correlation/test_scoring.py` asserts they stay None and are
# ignored. `class_i`/`class_j`/`ne_i`/`ne_j` are carried for future scorers and for provenance;
# the built-in AdditiveScorer scores on the affinities already resolved from them.
get_scorer  # unused function (netcorenoc/api/routes_scorer.py)
# v0.18.0 — how the RUNNING scorer is behaving. Same shape as `get_scorer` above: a
# FastAPI handler registered by decorator and never called by name.
get_correlation  # unused function (netcorenoc/api/learning/scorer.py)
# v0.19.0 — the model card's two routes. Same shape again: FastAPI handlers registered by
# decorator and never called by name.
get_models  # unused function (netcorenoc/api/learning/models.py)
register_fit  # unused function (netcorenoc/api/learning/models.py)
preview_scorer  # unused function (netcorenoc/api/routes_scorer.py)
set_scorer  # unused function (netcorenoc/api/routes_scorer.py)
rollback_scorer  # unused function (netcorenoc/api/routes_scorer.py)
class_i  # unused variable (netcorenoc/scoring.py:78)
class_j  # unused variable (netcorenoc/scoring.py:79)
ne_i  # unused variable (netcorenoc/scoring.py:81)
ne_j  # unused variable (netcorenoc/scoring.py:82)
severity_i  # unused variable (netcorenoc/scoring.py:86)
severity_j  # unused variable (netcorenoc/scoring.py:87)
topo_distance  # unused variable (netcorenoc/scoring.py:88)
probable_cause_i  # unused variable (netcorenoc/scoring.py:89)
probable_cause_j  # unused variable (netcorenoc/scoring.py:90)
event_type_i  # unused variable (netcorenoc/scoring.py:91)
event_type_j  # unused variable (netcorenoc/scoring.py:92)

# v0.7.0 — governance. FastAPI route handlers (registered by decorator, never called by name),
# plus `role_allows`, which is deliberately no longer called from `src/`.
#
# `role_allows` answers "may this role EVER hold this capability?" — the *ceiling* question. Since
# v0.7.0 the authorization path asks the different question "does this principal hold it right
# now?" and calls `resolve_capabilities` instead, so nothing in the runtime package calls
# `role_allows` any more. It is kept, exported, and documented because it is the oracle the
# generated authorization matrix and the governance-parity test compare the resolver against
# (`tests/security/test_rbac.py::test_authorization_matrix`,
# `tests/security/test_governance.py::test_empty_policy_resolves_exactly_to_the_v060_behaviour`): deleting
# it would leave the parity gate with nothing independent to check `ceiling ∩ ∅` against.
get_rbac_policy  # unused function (netcorenoc/api/routes_governance.py)
set_rbac_policy  # unused function (netcorenoc/api/routes_governance.py)
get_scope_policy  # unused function (netcorenoc/api/routes_governance.py)
set_scope_policy  # unused function (netcorenoc/api/routes_governance.py)
role_allows  # unused function (netcorenoc/rbac.py) - the ceiling oracle for the parity gate

# v0.8.0. `feedback_members` is the read path for the server-side membership record — the bag a
# label was about. Nothing in the runtime package reads it yet, because v0.8.0 CAPTURES and does not
# consume: the bias report needs only aggregates, and the consumer is v0.9.0's training loop.
#
# It is kept, exported and tested because it is the accessor that makes the release's headline
# property demonstrable at all — `tests/dataset/test_dataset.py::test_the_bag_survives_a_merge_that_
# destroys_every_other_trace` uses it to recover a bag after a merge has destroyed every other
# trace, which is the thing `docs/gates/v0.8.0-phase-0.md` §1 proved impossible before. Deleting it
# would leave that proof with nothing to assert against, and would make a future release re-derive
# a query this one already got right.
#
# **v0.9.1: the path in the comment below was `store/learning/dataset.py` until DECISIONS #128 moved the
# label row's children to `store/learning/feedback.py`.** Vulture matches by NAME, not by path, so this
# exemption followed the method silently and the gate stayed green while the comment pointed at the
# wrong file. Corrected here, and recorded in `docs/ROADMAP.md` — an allowlist that cannot notice a
# move is an allowlist whose provenance decays without anything going red.
feedback_members  # unused method (netcorenoc/store/learning/feedback.py) - the recovered-bag accessor

# v0.9.1. `feedback_exclusion` is the exact structural analogue for the child table migration `0010`
# added: the read path for **which members the operator marked as not belonging**. It is unused in
# the runtime package for the same reason and at the same point in the same arc — this release
# CAPTURES the assertion and does not consume it. The bias and shadow reports need only aggregates
# (`excluded_count`, and `m * (n - m)` computed from the label row), and the consumer of the member
# ids themselves is v0.10.0, where an asserted negative pair becomes a training row.
#
# It is kept for the reason its sibling is kept, and one more. `tests/lifecycle/test_partial_split.py` uses it
# to assert the release's central claim — that a partial split records `marked` and nothing else —
# in six places, including the withdrawn-marks test that proves a corrected verdict REPLACES the
# marking rather than merging it. Without the accessor those assertions would each hand-roll the
# same `SELECT ... ORDER BY position`, putting schema knowledge in the test suite and leaving
# v0.10.0 to re-derive a query this release already got right.
feedback_exclusion  # unused method (netcorenoc/store/learning/feedback.py) - the marked-members accessor

# The two dataset-retention handlers, for the same reason as the governance handlers above:
# they are registered through `DeclaredRoutes`' decorators, so nothing calls them by name.
get_retention  # unused function (netcorenoc/api/routes_admin.py)
set_retention  # unused function (netcorenoc/api/routes_admin.py)

# --- v0.9.0: shadow mode ---------------------------------------------------------------------
# The measurements the shadow report reads and vulture cannot see reaching, because the report
# addresses them through a dict built by `collect`. Each is a NUMBER THE RELEASE PROMISED TO
# PUBLISH — the online sampling cost in rows and microseconds, and whether a fit ever happened —
# so deleting one to satisfy a dead-code check would delete evidence, not code.
sampled
score_ns
trained
# `Store.shadow_opinions` is the admin-side read of the sampled opinions. Not called from the
# report (which uses the richer `shadow_skew_rows` join) and kept because it is the only way to
# read the table without the join — the surface a later release's evaluator needs.
shadow_opinions
# `LabelledPair` fields carried for provenance rather than for the fit: `incumbent_linked` is the
# champion's decision (a comparison basis, never a target) and `evaluated_at` is the leakage
# vector's clock. Both are read by tests and by v0.10.0's split; neither is a feature.
incumbent_linked
evaluated_at

# --- v0.11.0, champion/challenger -----------------------------------------------------------
# Route handlers (registered via decorators, exactly like every other entry above) plus two names
# vulture cannot see reached.
#
# **Eight store methods were listed here in Phase 3 and have been REMOVED in Phase 5**, because the
# routes now reach them and the entries had outlived their reason. An allowlist entry that survives
# its justification is how this file stops being a list of exceptions and becomes a list of things
# nobody checks.
_.scorer_model_version_id  # set on every load path (netcorenoc/scorer_lifecycle.py)
document_for  # the inverse of scorer_for (netcorenoc/model_version.py)
get_promotion  # unused function (netcorenoc/api/routes_promotion.py)
propose_promotion  # unused function (netcorenoc/api/routes_promotion.py)
# --- v0.16.0, the situation lifecycle ---------------------------------------------------------
# The five operator gestures' route handlers, registered by decorator exactly like every other
# handler above. `move_alarm` and `merge_situations` are NOT listed: each shares its name with a
# `Store` method the routes call, and vulture matches by name — so listing them would silence the
# store method too, which is the failure mode the v0.9.1 block at line 110 records.
clear_alarm  # unused function (netcorenoc/api/routes_annotate.py)
clear_alarms  # the bulk form, v0.16.5 (netcorenoc/api/situations/annotate.py)
name_situation  # unused function (netcorenoc/api/routes_annotate.py)
split_situation  # unused function (netcorenoc/api/routes_lifecycle.py)
# `Store.event_members` is the ordered-snapshot accessor, the exact counterpart of
# `feedback_members` at line 114 and listed for the identical reason: the training join reads the
# snapshot through SQL, so nothing in `src/` calls this by name — and it is the only way to read a
# gesture's bag back without that join, which is the surface a reader and the tests need.
event_members
# --- v0.16.1, the bag key ----------------------------------------------------------------------
# `UNKEYED_BAG` is the sentinel migration `0015` writes into every pre-existing `feedback` row, and
# the only place `src/` needs it is the DEFAULT clause of a SQL statement, which vulture cannot
# read. It is a named constant rather than a bare `""` for the reason `0011`'s three-state columns
# are: a sentinel with a meaning belongs beside the code that would otherwise repeat the literal,
# and `tests/dataset/test_bag_identity.py` asserts against the name so the two cannot drift.
UNKEYED_BAG  # the pre-0015 sentinel (netcorenoc/store/learning/feedback.py)
# --- v0.17.1, the bundled tables' citations ------------------------------------------------------
# `BUNDLED_SOURCES` names the standard or registry behind every public-data table in
# `ingest/vocabulary/known_oids.py` (DECISIONS #344). Nothing in `src/` reads it yet — the console's source
# line is the reader it is for — and `tests/ingest/test_known_oids.py` reaches it through `vars()` while
# deriving the table set from the module, which is an access no static scan can see.
#
# **One entry, deliberately.** The first shape of this was five `<NAME>_SOURCE` constants, which
# meant five lines here and a sixth to remember for every table a later release adds — the
# hand-written list this repository keeps getting wrong (F92, F98, F112, F113, F114, F121). Folded
# into one mapping, adding a table needs no change to this file at all: the guard fails until the
# citation is written, which is the thing that should be required.
BUNDLED_SOURCES  # every bundled table's citation (netcorenoc/ingest/vocabulary/known_oids.py)
# --- v0.21.0, maintenance windows -----------------------------------------------------------
# **Route handlers, registered by a decorator and never called by name.** `split_situation` above
# is here for the identical reason and has been since v0.16.0: FastAPI holds the reference, `src/`
# holds none, and a static scan sees a function nobody calls. They are listed one per line rather
# than suppressed by a pattern, because a pattern would also hide a handler that had genuinely
# stopped being registered — which is the failure `tests/api/test_declaration.py` exists to catch and
# this file must not undo.
list_windows  # GET /api/maintenance-windows (netcorenoc/api/network/maintenance.py)
create_window  # POST /api/maintenance-windows
read_window  # GET /api/maintenance-windows/{wid}
update_window  # POST /api/maintenance-windows/{wid}
preview_window  # POST /api/maintenance-windows/preview (network/maintenance_ops.py)
end_window  # POST /api/maintenance-windows/{wid}/end
extend_window  # POST /api/maintenance-windows/{wid}/extend
list_timezones  # GET /api/timezones (netcorenoc/api/network/inventory.py)
# **Pydantic validators**, held by the model's own schema rather than by a caller. Same shape as
# the handlers above: the decorator is the reference. Each one is the single semantic authority
# for the field it names, so the refusal an agent reads comes from exactly one place.
_check_oid  # CollectionRuleIn: an OID rule's arc shape
_check_kind  # CollectionRuleIn: the fields a rule kind may carry
_check_tz  # _WindowBody: the zone must be one THIS host can resolve
_check_window  # _WindowBody: starts before ends, and the duration is sane
# **The index horizons**, read by `tests/lifecycle/test_maintenance_window.py` and by nothing in `src/` —
# they are the engine's declaration of how far either side of now the snapshot reaches, and
# `store/maintenance/compiled.py` restates them as literals because the layer model forbids the store
# importing the engine. The test asserts the two against each other, so a scan that could see it
# would find them used; this file is what stands in for that.
TRAILING_GRACE_S  # netcorenoc/engine/mw/index.py
LEADING_HORIZON_S  # netcorenoc/engine/mw/index.py

# v0.22.0: route handlers registered by decorator; FastAPI calls them, vulture cannot see it.
notices  # netcorenoc/api/cases/attention.py
unsnooze  # netcorenoc/api/cases/attention.py
put_rule  # netcorenoc/api/network/catalogue.py
delete_rule  # netcorenoc/api/network/catalogue.py
import_file  # netcorenoc/api/network/catalogue.py
clear_imported  # netcorenoc/api/network/catalogue.py
element  # netcorenoc/api/network/elements.py
grade  # netcorenoc/ingest/vocabulary/trappack.py — called by tools/trappack_build.py, which builds the pack
set_subject_access  # netcorenoc/api/access/governance.py
set_my_avatar  # netcorenoc/api/access/people.py
drop_my_avatar  # netcorenoc/api/access/people.py
set_my_profile  # netcorenoc/api/access/people.py
set_user_avatar  # netcorenoc/api/access/people.py
drop_user_avatar  # netcorenoc/api/access/people.py
set_user_profile  # netcorenoc/api/access/people.py
reset_user_password  # netcorenoc/api/access/people.py (ADR #453)

# v0.26.0: route handlers registered by decorator (ADRs #405, #412, #413).
get_decider  # netcorenoc/api/learning/decider.py
set_decider  # netcorenoc/api/learning/decider.py
get_autonomy  # netcorenoc/api/learning/decider.py
stop_autonomy  # netcorenoc/api/learning/decider.py
get_search  # netcorenoc/api/learning/decider.py
start_search  # netcorenoc/api/learning/decider.py
stop_search  # netcorenoc/api/learning/decider.py
get_judge  # netcorenoc/api/learning/decider.py
# v0.27.0: route handler registered by decorator (ADR #428).
answer_proposal  # netcorenoc/api/situations/proposals.py
# Dataclass fields serialised by `asdict` into the manifest, the search record and the settings row.
trace_every  # netcorenoc/engine/model/gam_fit.py — FitResult, charted as the train/validation trace
train_loss  # netcorenoc/engine/model/search.py — Trial, charted beside the validation loss
set_at  # netcorenoc/engine/operate/autonomy.py — Settings, shown in the autonomy history
# v0.29.0 (ADR #436): `MoveIn`'s model validator — exactly one of `alarm_id` / `alarm_ids` — held
# by the model's schema like the validators above; and the store's read of a move's set, which
# `tests/lifecycle/test_lifecycle.py` asserts against what the route wrote (the history route
# reads the count in SQL, so nothing in `src/` calls it by name).
_one_form  # netcorenoc/api/models/restructure.py
event_moved  # netcorenoc/store/situations/situation_events.py
# v0.30.0: route handlers registered by decorator (ADRs #444-#446)
get_snmp  # netcorenoc/api/settings/snmp.py
set_snmp  # netcorenoc/api/settings/snmp.py
get_email  # netcorenoc/api/settings/email.py
set_email  # netcorenoc/api/settings/email.py
test_email  # netcorenoc/api/settings/email.py
login_options  # netcorenoc/api/access/recovery.py
request_reset  # netcorenoc/api/access/recovery.py
confirm_reset  # netcorenoc/api/access/recovery.py
api_reference  # netcorenoc/api/web/apidoc.py
openapi_schema  # netcorenoc/api/web/apidoc.py

# ADR #448 — `LinkRow` is the `link` table's column order, handed whole to `executemany`; these two
# fields are positional and nothing reads them by name.
_.alarm_a  # unused variable (netcorenoc/store/situations/batch_writes.py)
_.alarm_b  # unused variable (netcorenoc/store/situations/batch_writes.py)
# ADR #448 — `pick_root` inlines these two in its hot loop; they remain the definition the loop is
# held to (`tests/correlation/test_rootcause.py`) and the readable statement of what it computes.
_.class_lead_prob  # unused method (netcorenoc/engine/correlate/rootcause.py)
_.device_lead_prob  # unused method (netcorenoc/engine/correlate/rootcause.py)
# The NOC plane (ADRs #454-#458): route handlers registered by decorator, pydantic's per-model
# configuration (read by pydantic, never by name), and a lease claim read by whoever checks it.
list_secrets  # unused function (netcorenoc/api/noc/secrets.py)
create_secret  # unused function (netcorenoc/api/noc/secrets.py)
executive_summary  # unused variable (netcorenoc/api/models/cases.py)
current_analysis  # unused variable (netcorenoc/api/models/cases.py)
noc_next_step  # unused variable (netcorenoc/api/models/cases.py)
customer_next_step  # unused variable (netcorenoc/api/models/cases.py)
list_cases  # unused function (netcorenoc/api/cases/cases.py)
case_kpis  # unused function (netcorenoc/api/cases/cases.py)
get_case  # unused function (netcorenoc/api/cases/cases.py)
take_case  # unused function (netcorenoc/api/cases/cases.py)
release_case  # unused function (netcorenoc/api/cases/cases.py)
update_case  # unused function (netcorenoc/api/cases/cases.py)
set_status  # unused function (netcorenoc/api/cases/cases.py)
resolve_case  # unused function (netcorenoc/api/cases/cases.py)
case_feed  # unused function (netcorenoc/api/cases/case_feed.py)
post_to_case  # unused function (netcorenoc/api/cases/case_feed.py)
people  # unused function (netcorenoc/api/cases/case_feed.py)
secret_detail  # unused function (netcorenoc/api/noc/secrets.py)
update_secret  # unused function (netcorenoc/api/noc/secrets.py)
delete_secret  # unused function (netcorenoc/api/noc/secrets.py)
reveal_secret  # unused function (netcorenoc/api/noc/secrets.py)
agent_access  # unused function (netcorenoc/api/noc/secrets.py)
check_now  # unused function (netcorenoc/api/noc/secrets.py)
list_grants  # unused function (netcorenoc/api/noc/noc_access.py)
set_grant  # unused function (netcorenoc/api/noc/noc_access.py)
agent_view  # unused function (netcorenoc/api/noc/noc_access.py)
issue_lease  # unused function (netcorenoc/api/noc/noc_access.py)
introspect  # unused function (netcorenoc/api/noc/noc_access.py)
revoke_lease  # unused function (netcorenoc/api/noc/noc_access.py)
_.model_config  # unused variable (netcorenoc/api/models/noc.py)
_.iat  # unused variable (netcorenoc/engine/noc/lease.py)
run  # unused function (netcorenoc/api/noc/noc_exec.py)
forget_host_key  # unused function (netcorenoc/api/noc/noc_exec.py)
list_playbooks  # unused function (netcorenoc/api/cases/playbooks.py)
create_playbook  # unused function (netcorenoc/api/cases/playbooks.py)
get_playbook  # unused function (netcorenoc/api/cases/playbooks.py)
update_playbook  # unused function (netcorenoc/api/cases/playbooks.py)
enable_playbook  # unused function (netcorenoc/api/cases/playbooks.py)
run_playbook  # unused function (netcorenoc/api/cases/playbooks.py)
hire_agent  # unused function (netcorenoc/api/agents/agents.py)
get_agent  # unused function (netcorenoc/api/agents/agents.py)
update_agent  # unused function (netcorenoc/api/agents/agents.py)
invoke_agent  # unused function (netcorenoc/api/agents/agents.py)
pause_agent  # unused function (netcorenoc/api/agents/agents.py)
resume_agent  # unused function (netcorenoc/api/agents/agents.py)
terminate_agent  # unused function (netcorenoc/api/agents/agents.py)
rotate_key  # unused function (netcorenoc/api/agents/agents.py)
get_run  # unused function (netcorenoc/api/agents/agents.py)
finish_run  # unused function (netcorenoc/api/agents/agents.py)
assign_case  # unused function (netcorenoc/api/cases/case_agents.py)
escalate_case  # unused function (netcorenoc/api/cases/case_agents.py)
mcp_endpoint  # unused function (netcorenoc/api/agents/mcp_endpoint.py)
_.redirect_request  # unused method (netcorenoc/engine/noc/webhook.py): urllib calls it
list_agents  # unused function (netcorenoc/api/agents/agents.py)
_.icon  # unused variable (netcorenoc/api/models/agents.py): read by model_dump
_.adapter_config  # unused variable (netcorenoc/api/models/agents.py)
_.wake_on_assignment  # unused variable (netcorenoc/api/models/agents.py)
_.heartbeat_s  # unused variable (netcorenoc/api/models/agents.py)
_.escalate_after_s  # unused variable (netcorenoc/api/models/agents.py)
_.run_timeout_s  # unused variable (netcorenoc/api/models/agents.py)
_.budget_month_cents  # unused variable (netcorenoc/api/models/agents.py)
my_access  # unused function (netcorenoc/api/noc/noc_access.py)
provider_models  # unused function (netcorenoc/api/noc/providers.py)
# ADR #473: the customers' routes, registered by their decorators.
list_customers  # unused function (netcorenoc/api/customers/customers.py)
get_customer  # unused function (netcorenoc/api/customers/customers.py)
set_instructions  # unused function (netcorenoc/api/customers/customers.py)
set_memory  # unused function (netcorenoc/api/customers/customers.py)
create_contact  # unused function (netcorenoc/api/customers/customers.py)
update_contact  # unused function (netcorenoc/api/customers/customers.py)
delete_contact  # unused function (netcorenoc/api/customers/customers.py)
upload_doc  # unused function (netcorenoc/api/customers/customer_docs.py)
read_doc  # unused function (netcorenoc/api/customers/customer_docs.py)
download_doc  # unused function (netcorenoc/api/customers/customer_docs.py)
delete_doc  # unused function (netcorenoc/api/customers/customer_docs.py)
find_circuits  # unused function (netcorenoc/api/customers/circuits.py)
list_circuits  # unused function (netcorenoc/api/customers/circuits.py)
import_circuits  # unused function (netcorenoc/api/customers/circuits.py)
create_circuit  # unused function (netcorenoc/api/customers/circuits.py)
get_circuit  # unused function (netcorenoc/api/customers/circuits.py)
update_circuit  # unused function (netcorenoc/api/customers/circuits.py)
note_circuit  # unused function (netcorenoc/api/customers/circuits.py)
delete_circuit  # unused function (netcorenoc/api/customers/circuits.py)
_.party_kind  # unused variable (netcorenoc/api/models/customers.py): read by model_dump
_.escalation_level  # unused variable (netcorenoc/api/models/customers.py)
_.phone  # unused variable (netcorenoc/api/models/customers.py)
_.hours  # unused variable (netcorenoc/api/models/customers.py)
_.a_end  # unused variable (netcorenoc/api/models/customers.py)
_.z_end  # unused variable (netcorenoc/api/models/customers.py)
_.bandwidth  # unused variable (netcorenoc/api/models/customers.py)
_.service  # unused variable (netcorenoc/api/models/customers.py)
_.rfs_date  # unused variable (netcorenoc/api/models/customers.py)
_.cease_date  # unused variable (netcorenoc/api/models/customers.py)
open_case  # unused function (netcorenoc/api/cases/cases.py) — ADR #480
get_mail  # unused function (netcorenoc/api/customers/customer_mail.py) — ADR #481
set_mail  # unused function (netcorenoc/api/customers/customer_mail.py)
test_mail  # unused function (netcorenoc/api/customers/customer_mail.py)
login_code  # unused function (netcorenoc/api/access/two_factor.py) — ADR #482
new_recovery_codes  # unused function (netcorenoc/api/access/two_factor.py)
reset_my_two_factor  # unused function (netcorenoc/api/access/two_factor.py)
reset_user_two_factor  # unused function (netcorenoc/api/access/two_factor.py)
audit_facets  # unused function (netcorenoc/api/access/audit.py) — ADR #486
detect_ollama  # unused function (netcorenoc/api/noc/providers.py) — ADR #487
try_model  # unused function (netcorenoc/api/noc/providers.py)
related_situations  # unused function (netcorenoc/api/situations/related.py) — ADR #489
# ADR #494: the brokers' request validators (pydantic calls them) and routes (their decorators
# register them).
_trimmed  # _BrokerBody: names and descriptions without surrounding blanks
_by_intake  # BrokerIn: what each intake requires, said in words
_numbered  # ProxyBatchIn: a batch numbers exactly first..last
list_brokers  # unused function (netcorenoc/api/brokers/brokers.py)
read_broker  # unused function (netcorenoc/api/brokers/brokers.py)
rotate_token  # unused function (netcorenoc/api/brokers/brokers.py)
set_subject_scope  # unused function (netcorenoc/api/access/governance.py) — ADR #499
send_email  # unused function (netcorenoc/api/cases/case_email.py) — ADR #500
email_draft  # unused function (netcorenoc/api/cases/case_email.py)
get_playbook_version  # unused function (netcorenoc/api/cases/playbooks.py) — ADR #501
try_mailbox  # unused function (netcorenoc/api/customers/customer_mailbox.py) — ADR #510
save_mailbox  # unused function (netcorenoc/api/customers/customer_mailbox.py) — ADR #510
start_signin  # unused function (netcorenoc/api/settings/mail_signin.py) — ADR #510
poll_signin  # unused function (netcorenoc/api/settings/mail_signin.py) — ADR #510
compress_type  # unused attribute (netcorenoc/proxy/package.py) — zipfile.ZipInfo reads it, ADR #512
external_attr  # unused attribute (netcorenoc/proxy/package.py) — zipfile.ZipInfo reads it, ADR #512
delete_broker  # unused function (netcorenoc/api/brokers/broker_admin.py) — a route, ADR #511
quarantine_summary  # unused function (netcorenoc/api/access/audit.py) — a route, ADR #516
my_mentions  # unused function (netcorenoc/api/cases/attention.py) — a route, ADR #518
read_mentions  # unused function (netcorenoc/api/cases/attention.py) — a route, ADR #518
mentionable  # unused function (netcorenoc/api/cases/case_feed.py) — a route, ADR #518
get_broker_snmp  # unused function (netcorenoc/api/brokers/broker_snmp.py) — a route, ADR #525
set_broker_snmp  # unused function (netcorenoc/api/brokers/broker_snmp.py) — a route, ADR #525
follow_default_snmp  # unused function (netcorenoc/api/brokers/broker_snmp.py) — a route, ADR #525
routine_guide_view  # unused function (netcorenoc/api/cases/routine_tools.py) — a route, ADR #533
check_playbook  # unused function (netcorenoc/api/cases/routine_tools.py) — a route, ADR #533
get_person  # unused function (netcorenoc/api/access/people.py) — a route, ADR #533

# ADR #539: `PlaybookIn` takes the tree as `document` or `draft_id`, exactly one; `RoutineCheckIn`
# takes it from one place — model validators held by the model's schema, as `_one_form` above.
_one_tree  # netcorenoc/api/models/cases.py
_one_source  # netcorenoc/api/models/cases.py
# ADR #540: availability — routes registered by decorator, pydantic fields and a model_validator.
get_availability  # unused function (netcorenoc/api/settings/availability.py) — a route
set_thresholds  # unused function (netcorenoc/api/settings/availability.py) — a route
record_run  # unused function (netcorenoc/api/settings/availability.py) — a route
get_broker_availability  # unused function (netcorenoc/api/settings/availability.py) — a route
set_broker_availability  # unused function (netcorenoc/api/settings/availability.py) — a route
_.spool_pct  # pydantic field (netcorenoc/api/models/settings.py), read by model_dump
_.backup_max_age_h  # pydantic field (netcorenoc/api/models/settings.py)
_.drill_max_age_d  # pydantic field (netcorenoc/api/models/settings.py)
_.probe_max_age_s  # pydantic field (netcorenoc/api/models/settings.py)
_._ordered  # pydantic `model_validator` (netcorenoc/api/models/settings.py)
# ADR #542: the pods' size — a route registered by decorator, and its model's validator.
set_pod_size  # unused function (netcorenoc/api/settings/availability.py) — a route
_._both_or_neither  # pydantic `model_validator` (netcorenoc/api/models/settings.py)
# The leader's next tick picks up a Kubernetes step's result by itself; the tests wait for the
# step instead of ticking twice (ADR #558).
_.settle  # unused method (netcorenoc/engine/model/search_job.py)
# ADRs #570-#574: single sign-on and SCIM 2.0 — routes registered by decorator, and the step-up
# model's validator.
begin_sign_in  # unused function (netcorenoc/api/access/sso.py) — a route
callback  # unused function (netcorenoc/api/access/sso.py) — a route
begin_confirmation  # unused function (netcorenoc/api/access/sso.py) — a route
flow_outcome  # unused function (netcorenoc/api/access/sso.py) — a route
provider_logout  # unused function (netcorenoc/api/access/sso.py) — a route
set_sign_in_way  # unused function (netcorenoc/api/access/sign_in_way.py) — a route
get_sso  # unused function (netcorenoc/api/settings/sso.py) — a route
test_sso  # unused function (netcorenoc/api/settings/sso.py) — a route
set_sso  # unused function (netcorenoc/api/settings/sso.py) — a route
new_scim_token  # unused function (netcorenoc/api/settings/sso.py) — a route
drop_scim_token  # unused function (netcorenoc/api/settings/sso.py) — a route
read_user  # unused function (netcorenoc/api/access/scim.py) — a route
replace_user  # unused function (netcorenoc/api/access/scim.py) — a route
change_user  # unused function (netcorenoc/api/access/scim.py) — a route
read_group  # unused function (netcorenoc/api/access/scim.py) — a route
replace_group  # unused function (netcorenoc/api/access/scim.py) — a route
change_group  # unused function (netcorenoc/api/access/scim.py) — a route
_._one_way  # pydantic `model_validator` (netcorenoc/api/models/noc.py)
# ADRs #579-#583: the plugins' routes, registered by decorator, and a table PyYAML reads by name.
add_plugin  # unused function (netcorenoc/api/customers/customer_plugins.py) — a route
check_plugin  # unused function (netcorenoc/api/customers/customer_plugins.py) — a route
change_plugin  # unused function (netcorenoc/api/customers/customer_plugins.py) — a route
remove_plugin  # unused function (netcorenoc/api/customers/customer_plugins.py) — a route
find_choices  # unused function (netcorenoc/api/customers/plugin_runs.py) — a route
look_plugin  # unused function (netcorenoc/api/customers/plugin_runs.py) — a route
trust_plugin  # unused function (netcorenoc/api/customers/plugin_runs.py) — a route
switch_plugin  # unused function (netcorenoc/api/customers/plugin_runs.py) — a route
try_plugin  # unused function (netcorenoc/api/customers/plugin_runs.py) — a route
deliver_again  # unused function (netcorenoc/api/customers/plugin_runs.py) — a route
use_plugin  # unused function (netcorenoc/api/cases/case_plugins.py) — a route
case_ticket  # unused function (netcorenoc/api/cases/case_tickets.py) — a route
less_minutes  # unused variable (netcorenoc/api/models/sla.py) — a field read by name
get_sla  # unused function (netcorenoc/api/customers/sla.py) — a route
set_sla  # unused function (netcorenoc/api/customers/sla.py) — a route
add_outage  # unused function (netcorenoc/api/customers/sla.py) — a route
change_outage  # unused function (netcorenoc/api/customers/sla.py) — a route
delete_outage  # unused function (netcorenoc/api/customers/sla.py) — a route
yaml_implicit_resolvers  # unused variable (netcorenoc/engine/plugins/yamldoc.py) — PyYAML's own
# ADR #581: the two methods urllib calls by name to open a connection.
_.http_open  # unused method (netcorenoc/crosscutting/net/outbound.py) — urllib's protocol
_.https_open  # unused method (netcorenoc/crosscutting/net/outbound.py) — urllib's protocol
case_file  # unused function (netcorenoc/api/cases/case_files.py) — a route, ADR #595
case_trace  # unused function (netcorenoc/api/cases/case_files.py) — a route, ADR #595
case_readings  # unused function (netcorenoc/api/cases/case_files.py) — a route, ADR #594
case_files  # unused function (netcorenoc/api/cases/case_files.py) — a route, ADR #602
case_file_text  # unused function (netcorenoc/api/cases/case_files.py) — a route, ADR #602
case_file_changes  # unused function (netcorenoc/api/cases/case_files.py) — a route, ADR #602
attach  # unused function (netcorenoc/api/cases/case_attach.py) — a route, ADR #602
remove  # unused function (netcorenoc/api/cases/case_attach.py) — a route, ADR #602
set_broker_signals  # unused function (netcorenoc/api/brokers/broker_signals.py) — a route, ADR #605
watch_element  # unused function (netcorenoc/api/brokers/broker_signals.py) — a route, ADR #605
try_message  # unused function (netcorenoc/api/brokers/broker_syslog.py) — a route, ADR #606
save_message  # unused function (netcorenoc/api/brokers/broker_syslog.py) — a route, ADR #606
delete_message  # unused function (netcorenoc/api/brokers/broker_syslog.py) — a route, ADR #606
element_syslog  # unused function (netcorenoc/api/brokers/broker_syslog.py) — a route, ADR #606
situation_syslog  # unused function (netcorenoc/api/brokers/broker_syslog.py) — a route, ADR #606
case_log  # unused function (netcorenoc/api/cases/case_signals.py) — a route, ADR #606
case_impact  # unused function (netcorenoc/api/cases/case_signals.py) — a route, ADR #609
read_records  # unused function (netcorenoc/api/customers/records.py) — a route, ADR #611
keep_records  # unused function (netcorenoc/api/customers/records.py) — a route, ADR #611
add_cable  # unused function (netcorenoc/api/network/cables.py) — a route, ADR #608
remove_cable  # unused function (netcorenoc/api/network/cables.py) — a route, ADR #608
delete_broker_access  # unused function (netcorenoc/api/brokers/broker_access.py) — a route, ADR #612
test_broker_access  # unused function (netcorenoc/api/brokers/broker_access.py) — a route, ADR #612
gnmi_targets  # unused function (netcorenoc/api/brokers/broker_gnmi.py) — a route, ADR #612
set_collector  # unused function (netcorenoc/api/brokers/broker_gnmi.py) — a route, ADR #612
use_customer_broker  # unused function (netcorenoc/api/customers/customer_brokers.py) — a route, ADR #613
circuit_states  # unused function (netcorenoc/api/customers/circuit_live.py) — a route, ADR #614
circuit_port  # unused function (netcorenoc/api/customers/circuit_live.py) — a route, ADR #614

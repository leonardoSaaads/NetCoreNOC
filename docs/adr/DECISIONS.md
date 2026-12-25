# Decisions

Every scope-ambiguity resolution and notable engineering choice, numbered, with the reason. The
format and the rules that govern this file — about six lines an entry, numbered in sequence and
never renumbered, superseded by reference rather than by edit — are in [`README.md`](README.md).

**v0.15.0 removed the 50 entries that no code and no live document cited, and condensed the 146 that
survive** (#201). Nothing was renumbered: `src/` and `tests/` cite **130 distinct numbers in 295
places**, several as *"argued in #N rather than asserted"*, and
`tests/test_documentation.py::test_every_decision_number_cited_in_the_tree_resolves_to_an_entry`
fails if one of them stops resolving. The full original text of every entry — deleted or
condensed — is at commit `3ecf237`; [`../record.md`](../record.md) has the command, and it is worth
using when an entry below reads as an assertion rather than an argument: the argument is there.

# v0.1.0 – v0.4.0 — the correlator, identity, the entity model, hardening

## 3. Alarm instance heuristic

- **Decision**: `ifIndex` when present, else the first payload varbind's value, else empty; capped
  at 120 characters. (v0.1.0)
- **Reason**: `ifIndex` is the standard instance for the built-in link traps, and for vendor traps
  the first payload varbind is in practice the entity identifier. A volatile one degrades dedup
  gracefully rather than breaking it.

## 15. Auth throttle and login lockout are in-memory, single process

- **Decision**: in memory, matching the existing rate limiter; lockouts still audited durably.
  (v0.2.0)
- **Reason**: a single-node NOC tool restarts rarely, so the reset-on-restart window is acceptable
  and recorded as residual risk. Durable lockout is a roadmap item if this ever runs multi-node.

## 21. SNMPv1 `ne.ip` is the UDP source, not the trap's agent-address

- **Decision**: identity is the UDP source; `agent-addr` stays visible as a varbind and is never
  trusted as identity. (v0.3.0)
- **Reason**: the UDP source is the same identity v2c uses and is not spoofable at the application
  layer. Security-relevant ambiguity resolves toward the stricter option.

## 22. Migration `0003` is additive; the v0.2.0 alarm UNIQUE is kept for one version

- **Decision**: add the entity-based unique index beside the device-based one rather than replacing
  it. (v0.3.0)
- **Reason**: the additive path applies cleanly onto a populated database and avoids toggling
  foreign keys inside a migration. The two keys never conflict, because an alarm's instance always
  carries its entity's discriminator.

## 29. `OPTICORR_API_TOKEN` is removed, and its tests move to service tokens

- **Decision**: setting it is a hard startup error naming the migration path; the retained tests
  mint a real admin service token. (v0.3.0)
- **Reason**: a deliberate behaviour change, and the replacements are stronger — they pin the
  hard-error behaviour *and* prove the sanctioned replacement grants the same access.

## 34. Rebrand to NetCoreNOC — a gated rename

- **Decision**: package, environment prefix, cookie and CSRF header renamed, with the legacy
  variables accepted for one version. (v0.4.0)
- **Reason**: the rename changes names, never behaviour, and the gate proves it: 226 tests green
  under the new package name and a **byte-identical** `make eval` delta against the frozen baseline.
  Only the printed header brand changed.

## 35. Re-defer the `device_id` → `entity_id`/`ne_id` cutover

- **Decision**: not in v0.4.0; recorded in the roadmap rather than left silently half-done. (v0.4.0)
- **Reason**: a hardening release, and the cutover is behaviour-adjacent churn on the hottest path
  with no safety benefit. Still open.

## 36. Re-defer typed relations and device-archetype clustering

- **Decision**: not in v0.4.0. (v0.4.0)
- **Reason**: both are new inference in a release that adds none. Archetype clustering is what
  v0.17.0 would need and still does not have.

## 37. New fault and abuse scenarios are engine-driven tests, not scored corpus additions

- **Decision**: author them through the declarative DSL and assert the outcome; the scored corpus
  stays frozen. (v0.4.0)
- **Reason**: adding scored scenarios changes the denominators and moves the gated metrics off the
  frozen baseline, for no benefit — a scenario's *correctness* is exactly what a targeted assertion
  checks.

## 38. Role-aware UI: admin screens are pruned from the DOM, gating verified statically

- **Decision**: remove every panel whose role the caller lacks; verify by static analysis rather
  than a browser. (v0.4.0)
- **Reason**: a browser dependency for a P1 concern was outside the dev whitelist, and the
  security-relevant properties are assertable without one. **Superseded in v0.12.0 by #167.**

# v0.5.0 — structure and growth readiness

## 39. Extend the legacy env-alias deprecation window by one release

- **Decision**: keep the aliases and their warning; move the removal target. (v0.5.0)
- **Reason**: removing a still-warned compatibility path inside an organisation release is exactly
  the unrelated breaking change that release exists to avoid. It is a non-removal — strictly more
  compatible than the alternative.

# v0.6.0 — the scoring seam

## 43. The three configurability surfaces are resequenced across three releases

- **Decision**: v0.6.0 builds **only** the scoring seam; RBAC and scoping go to v0.7.0, customer
  models to what is now v0.16.0. (v0.6.0)
- **Reason**: three different risk profiles must not share a release. Scoring changes the *engine*
  and is gated by exact parity — a gate that only means something when nothing else can move a
  number. RBAC changes the *security perimeter*, where the failure is silent escalation. Customer
  models add a *new dependency and a new trust surface*. Reviewing them separately is the only way
  each review can be honest.

## 44. The external-API scoring criterion is rejected on the correlation hot path

- **Decision**: no outbound call ever decides a link; an external signal, if ever wanted, is
  advisory or offline. (v0.6.0)
- **Reason**: a per-decision network call at trap rate is a self-inflicted denial of service and an
  SSRF surface on the one path this project treats as sacred. The right answer to *"the formula is
  too rigid"* is a swappable **local** scorer. The strictest option is not having the socket, and
  `score()` is typed pure so the type system forecloses it.

## 45. The legacy `OPTICORR_*` environment aliases are removed

- **Decision**: any legacy variable present raises at startup, naming its replacement. (v0.6.0)
- **Reason**: a removed knob that silently no-ops is the worst outcome — an operator still setting
  the legacy allowlist would believe traps are filtered while every source is accepted. That is a
  *security* regression dressed as a compatibility one, and extending the window twice would make
  the deprecation meaningless.

## 46. Parameter bounds reject the degenerate, not merely the out-of-range

- **Decision**: named constants with a rationale each, plus a **reachability rule** — the threshold
  must sit a margin below the maximum achievable score and strictly above zero. One validation
  function; an invalid set is a 4xx that is never stored. (v0.6.0)
- **Reason**: a too-tight bound costs a little tuning range; a too-loose one lets an admin shatter
  or collapse every incident on a production NOC. Preview is a *warning* control, so the store must
  refuse the shape that cannot be right.

## 47. Provenance by reference: `situation.scorer_config_id`, not a copy of the parameters

- **Decision**: immutable append-only configuration rows, a one-row active pointer, and the id
  stored on each situation. Rollback re-points and never mutates. (v0.6.0)
- **Reason**: copying the parameters creates a second source of truth that can disagree with the
  table, and deriving *"what was active at time T"* from the audit log is archaeology a
  post-incident review cannot afford to get wrong. A foreign key answers the question by lookup.

## 48. Preview is a bounded in-memory re-partition of recent alarms, not an `eval/` run

- **Decision**: at most 5 000 recent alarms through the engine's own correlator in read-only mode,
  bounded by an alarm cap **and** a wall-clock budget, importing nothing from `eval/`. (v0.6.0)
- **Reason**: running the corpus harness would make a dev harness a runtime dependency of the HTTP
  surface and answer the wrong question — corpus behaviour, not *this operator's*. The learned
  matrices are held fixed because they are an input to a what-if, not an output. Preview reflects a
  recent window, so it is directional rather than exhaustive, and says so.

## 49. `LinkFeatures` reserves optional slots now, so later features are a minor bump

- **Decision**: carry seven `| None` fields, unused today. **Adding an optional field is a minor
  bump; changing or removing one is a major bump**, and a configuration whose declared major version
  the running code does not support is refused at activation. (v0.6.0)
- **Reason**: without the reservation the first real extension is a breaking change that would
  strand exactly the customer-supplied scorers the seam exists to enable.

## 50. Explainability becomes contractual: `LinkScore.terms`, not three fixed columns

- **Decision**: a sequence of named contributions; the store keeps writing the three columns, which
  is what keeps the schema, the API, the UI and the tests byte-identical. (v0.6.0)
- **Reason**: three fixed columns would force a future scorer to fabricate a class affinity it does
  not compute, or to lose its explanation — and the project's whole claim is that a grouping is
  auditable by inspection. General *requirement*, specific *storage* is the only combination that
  preserves today's bytes and leaves room for a scorer with five terms.

## 51. The ingest-latency envelope is skipped under a tracer, not widened

- **Decision**: skip the wall-clock bound when a line tracer is active, with the measurement written
  into the test. (v0.6.0)
- **Reason**: the **unmodified previous tree** breached the same bound under coverage and passed
  without it, so the breach is a property of the tracer. Widening a threshold to match a number
  rather than because the system changed silently weakens it for the untraced runs where it measures
  something. Zero trap loss stays unconditional.

## 52. The scoring contract types are `NamedTuple`s, not frozen dataclasses

- **Decision**: named tuples, with the terms a `tuple`. Measured **4.7×** faster than the dataclass
  and **+3.5 %** end-to-end on a full corpus replay — scoring was never the bottleneck. (v0.6.0)
- **Reason**: the rare case where the faster option is also the *stricter* one. A named tuple is
  genuinely immutable rather than raising on assignment, and returning a tuple means a scorer hands
  out its explanation rather than lending a mutable list. A "skip the guard for the built-in scorer"
  fast path was **rejected**: complicating the fail-safe wrapper to recover a fraction of 3.5 % is a
  bad trade.

# v0.7.0 — governance

## 53. The stored capability policy is an **intersection** with the ceiling, not a grant table

- **Decision**: resolved capabilities are `ceiling ∩ policy`; write-time rejection is a usability
  affordance and never the security control. (v0.7.0)
- **Reason**: an intersection cannot exceed its first operand, so an above-ceiling policy row is not
  *rejected* but **inert** — however it got there: a bypassed endpoint, a direct `sqlite3` write, a
  bad migration, a future second write path. That is the difference between *escalation is
  forbidden* and *escalation is impossible*. It also makes the property testable **as a property**,
  over hostile inputs rather than over the inputs a test happens to send.

## 54. An unset policy means the whole ceiling; a set-but-empty policy means nothing

- **Decision**: the absence of a subject row and a subject row with an empty set are different
  statements, stored differently. (v0.7.0)
- **Reason**: this is what makes empty-policy parity **structural** rather than a special case
  sprinkled through the resolver. An admin who deliberately grants a principal nothing must get
  nothing, not everything.

## 55. A malformed **capability** policy falls back to the ceiling; a malformed **scope** policy denies

- **Decision**: fail-open for capabilities, fail-closed for scope, with a warning and an audit row
  in both directions. (v0.7.0)
- **Reason**: failing closed on capabilities is a denial of service with no recovery path — the
  admin cannot reach the write capability to repair the policy that locked them out. Failing open on
  scope is a disclosure bug. Safe in both directions **only because admin is never scoped** (#58).
  The capability fallback is the shipped compiled baseline: the strictest state that is also
  recoverable.

## 56. The three roles stay compiled in; only their *restriction* is data-driven

- **Decision**: no custom roles. (v0.7.0)
- **Reason**: the ceiling model draws its whole strength from the permission map being *code*,
  reviewed as code. A runtime-defined role has no compiled ceiling, so the first operand of the
  intersection would become attacker-influenced data and the guarantee would collapse into a
  validation check. The role ranking's total order is also assumed by field shaping and the UI
  affordance gate.

## 57. Scope selectors resolve to element ids at read time, and the scope is a union of two layers

- **Decision**: store selectors, resolve them on every request; the two layers union. (v0.7.0)
- **Reason**: the appliance *discovers* elements continuously — that is the product — so resolving
  at write time would make an element that first reports after the policy was written invisible to a
  scope whose CIDR plainly covers it, and the failure would look like a correlation bug. They union
  because each is independently a restriction, and a per-principal scope is meant to *add* a named
  exception, which an intersection makes inexpressible.

## 58. Admin is never scoped

- **Decision**: the exemption is in the resolver, before any policy is read. (v0.7.0)
- **Reason**: this one rule is what makes every fail-closed branch in the release safe. If a
  malformed scope policy could hide elements from an admin, they could not see them, could not
  diagnose why, and would be one bad row from an appliance whose only fix is `sqlite3` on the host.
  Scoping an admin's *view* while leaving their *authority* intact would protect nothing anyway.

## 59. An out-of-scope situation member is redacted to a count and a type, never omitted silently

- **Decision**: list a situation if **at least one** member is in scope; show the rest as a count
  and an alarm class. (v0.7.0)
- **Reason**: omitting them turns a presentation control into a lie — an operator reading *"3
  alarms"* would triage an incident that spans 40 across a boundary they cannot see, and be
  confidently wrong. Hiding the whole situation fails the other way: a cross-boundary fibre cut is
  precisely what a scoped operator most needs to know about. Cardinality and type is strictly less
  than the situation id they already see.

## 60. Out-of-scope resources return **404**, produced by the same lookup that would find them

- **Decision**: the scope is a predicate *inside* the read, not a pre-check in front of it. (v0.7.0)
- **Reason**: 403 is an existence oracle. A separate pre-check is a **second decision site** that
  can drift from the query it guards, silently and one-directionally. As a predicate inside the
  read, *out of scope* and *absent* are indistinguishable by construction — including in timing,
  because it is the same query.

## 61. One shared candidate-selection helper, and preview keeps its bounds as arguments

- **Decision**: one selection function; preview's bounds become aliases of the correlator's.
  (v0.7.0)
- **Reason**: two copies with a test proving they agree *today* is the debt being closed. Sharing
  the engine's mutable window and storm accounting instead would drag engine state onto an HTTP path
  for a read-only question. The alias removed the second copy of the numbers, which was the actual
  drift risk.

## 62. Per-principal policy is keyed on the principal's identity, not its display name

- **Decision**: key on the primary key that already exists. (v0.7.0)
- **Reason**: keying on a name silently applies one operator's restriction to an unrelated service
  token that shares it — a cross-principal authorization bug appearing only once somebody picks a
  colliding name. The identity is what session revocation and the audit log already use, so a policy
  row, an audit row and a revocation all name the same thing.

## 63. An unset scope layer expresses no opinion; the visible set is the union of the layers that do

- **Decision**: generalising #54 — **unset** means *no opinion*, **set** (even to empty) means
  *exactly these*; visible is the union over the layers that express one. (v0.7.0)
- **Reason**: it satisfies every clause at once and adds the case a plain override gets wrong — role
  unset with the principal set gives the principal's set, so a per-principal restriction actually
  restricts. Intersecting would break the additive case that motivated the union in #57. It is also
  the stricter reading.

## 64. The admin's recovery capabilities are unremovable — structurally, not by validation

- **Decision**: a tiny recovery set re-added for the admin role inside the resolver. (v0.7.0)
- **Reason**: it preserves the central invariant *exactly*, because the set is a subset of the admin
  ceiling — a union with a subset cannot leave it. No stored policy, by any path, can produce an
  appliance an admin cannot repair. A validation check would guard only the paths it sits on. The
  set is the *recovery* surface only: governance can still restrict day-to-day authority.

# v0.7.1 — the write perimeter

## 65. A write is inside the perimeter or it is a defect, and it denies through the *existing* 404

- **Decision**: reuse the listing predicate rather than restating it. (v0.7.1, F34)
- **Reason**: one scope decision site. Reusing the listing predicate makes it impossible for the
  read and the write to disagree about what *"yours"* means; a second copy would drift
  one-directionally and silently. Denying through the existing 404 gives *out of scope* and *no such
  thing* the same status, body and timing by construction — #60 applied to writes.

## 66. Scope selectors resolve against element identity and address only, never operator-writable data

- **Decision**: remove operator-writable labels from the authorization decision entirely. (v0.7.1,
  F35)
- **Reason**: guarding the one write path that reaches editor-writable data leaves the escalation
  reachable by a future second path, and nothing would fail a test when it opened. Removing the
  input makes it **unexpressible**. The cost is real and stated: a label glob in an existing policy
  now matches by address or not at all.

## 67. The timeline filters on element identity, not on a rendered display string

- **Decision**: filter on the identity column. (v0.7.1, F35)
- **Reason**: **a display string must never be an authorization key.** Enforcing label uniqueness
  treats a symptom an operator can be talked out of, and the decision would still be keyed on a
  mutable string. One extra column in a query whose result the UI already renders identically is #66
  applied to the second path.

## 68. Feedback is idempotent per `(situation, verdict)`

- **Decision**: a *changed* verdict is a legitimate correction and applies once. (v0.7.1, F36)
- **Reason**: the effect is bounded by the **shape of the data** rather than by a policy someone can
  tune wrong — two possible verdicts, so total influence is bounded at two applications whatever
  anyone posts. A rate limiter only paces an attack. The cost is stated: an operator who genuinely
  wants to reinforce the same verdict twice cannot, and that is correct, because the second carries
  no new information.

## 69. The learning epoch belongs to a closed situation, not to feedback

- **Decision**: a parameter on the learning call, so the close path is untouched. (v0.7.1, F36)
- **Reason**: it restores what the learner's own docstring has said since v0.1.0. Global forgetting
  is a property of the correlation lifecycle, not of an operator's opinion about one grouping, and
  letting a write route drive it is the category error behind the finding.

## 70. A label write to a nonexistent target is a 404, and the affected tests are repaired, not weakened

- **Decision**: 404, plus an orphan cleanup; the three tests it broke are repaired by **giving them
  a real device**. (v0.7.1, F37)
- **Reason**: 404 is the only status keeping *does not exist* and *not yours* indistinguishable — a
  400 would be an existence oracle re-introduced by the fix for a different finding. The project
  rule is *"the change is the path only, never an assertion"*; this is an explicit exception,
  recorded because a test change inside a security patch must not pass unremarked.

## 71. No foreign key on `label` in a patch release

- **Decision**: close the write primitive, remove the orphans, leave the structural fix to a release
  that can carry a table rebuild. (v0.7.1, F37)
- **Reason**: a rebuild inside a security patch runs against every operator's populated database, is
  the one class of migration that can lose rows, and would make the diff unreviewable — which is the
  whole value of a security patch. Still open.

## 72. Truncation applies to the filtered set: the scope predicate moves into the SQL

- **Decision**: bind the element ids in the query, with the parameter count bounded. (v0.7.1, F38)
- **Reason**: filtering after truncation makes the defect rarer and therefore harder to find — the
  count still depends on out-of-scope volume, which is the worst property a disclosure control can
  have. It also gives parity **by construction**: the unrestricted branch runs byte-identical SQL.

## 73. One transaction discipline, implemented once

- **Decision**: one helper beside the perimeter closures, with the engine's internal commit removed
  so the API owns the boundary. (v0.7.1, F39)
- **Reason**: twenty copies of a commit-and-rollback block is twenty chances to forget, and the one
  forgotten is invisible until exploited. Middleware cannot work: by the time it sees the exception
  the lock is released and another caller may have committed. Removing the engine's commit makes
  feedback a single transaction in the order mutate → audit → commit.

## 74. The perimeter extraction is the next release's theme; this one records its shape and builds none

- **Decision**: name the extraction, leave every route handler textually unchanged. (v0.7.1)
- **Reason**: a security patch's value is a **reviewable diff**, and moving the files the fixes
  touch makes every fix hunk look like a move. One theme per version, and the risky thing *after*
  the safety net.

# v0.7.2 — the HTTP package

## 76. The perimeter boundary is "may this request proceed?", not "which file is it in?"

- **Decision**: classify by what a helper decides, not by where it sits. A scope check 400 lines
  away is perimeter; a parameter formatter beside the perimeter is not. (v0.7.2)
- **Reason**: classifying by location would split the write-side scope check from the read-side one,
  which is precisely the mistake F34 was. It is the only criterion under which *"authorization,
  scope and the transaction boundary keep exactly one implementation"* is checkable.

## 77. `Perimeter` is a class, because the alternative would edit the handlers

- **Decision**: a class holding the four pieces of state, with attribute rebinding as the only
  permitted edit. (v0.7.2)
- **Reason**: free functions change every call site, touching all forty handlers and forfeiting the
  parity proof that is this release's most valuable artefact. The cost is named honestly:
  `Perimeter` is now constructible outside the app factory.

## 78. A context object plus a mandatory local-rebinding block, so handler text never changes

- **Decision**: fifteen fields, confirmed empirically from the closure dependency graph, and the
  rebinding block is **mandatory** rather than stylistic. (v0.7.2)
- **Reason**: attribute access at each call site is tidier and the wrong trade — it edits all forty
  handlers, so the hash table proves nothing and *"behaviour did not move"* becomes an assertion
  instead of a measurement. With the block the diff of a 1 752-line split is *entirely* moves, and
  the linter catches a name bound but unused so it cannot rot.

## 79. The package is `api/`, one level deep — "prefer flat" is superseded for this subtree only

- **Decision**: an explicit supersession, for this subtree and no other. (v0.7.2)
- **Reason**: the subtree earned it — fourteen cohesive modules, none over 400 lines. Naming it
  `http` would shadow a stdlib package, and every existing import already says `api`. Superseding a
  standing preference quietly is how a project's rules stop meaning anything.

## 80. `ROUTE_SCOPE` is descriptive now and enforcing later

- **Decision**: one entry per non-public route with a justification on every `unscoped`, and
  `admin_only` asserted at import against the permission map so it is derived rather than a second
  authority. (v0.7.2)
- **Reason**: injecting the check changes control flow, and control flow is behaviour — in a release
  whose entire value is that behaviour did not change, that one decision would make every other gate
  unfalsifiable. Declare now, prove the declaration, enforce later. Still descriptive.

## 81. The module-size guard ships with a shrink-only debt allowlist, installed before the move

- **Decision**: add the guard **against the unmodified tree**, before anything moves. (v0.7.2)
- **Reason**: installing it first matters as much as its content — every later step is then measured
  by a rule that predates it, so the guard cannot have been shaped to fit the outcome. The *may not
  grow* clause stops an allowlisted module absorbing new code because it is already exempt.

## 84. The four source-reading tests get a new source, not new assertions

- **Decision**: point them at the concatenated package; two scanned tokens change spelling because
  that is the decorator object's literal new name. (v0.7.2)
- **Reason**: relaxing them to make a refactor look cleaner is the trade this release exists to
  refuse. A silently-vacuous guard is worse than a deleted one, so the helper **refuses a module it
  has not been told where to place** and asserts a floor on the concatenated length.

## 85. Sixteen modules, not fourteen: the 400-line guard outranks the planned module list

- **Decision**: two extra modules, leaving the perimeter at 361 lines. (v0.7.2)
- **Reason**: raising the threshold would gut the flagship artefact of the release in the release
  that installs it; a guard whose threshold moves to accommodate its author is not a guard. Headroom
  matters too — a file six lines under its limit is one where the next legitimate comment fails CI.

## 86. `audit_row` is reached through the context, to keep `mypy --strict` checking it

- **Decision**: bind it through the perimeter object rather than as a bare callable. (v0.7.2)
- **Reason**: a bare callable silently stops the type checker verifying the arguments at all
  twenty-five audit call sites — in the one helper where a wrong keyword is least acceptable, since
  it writes the attribution trail. A release claiming to change nothing must not quietly delete type
  coverage.

## 87. `rbac.py` joins the debt allowlist rather than losing the table or the prose

- **Decision**: 436 lines, owner named, seam recorded. (v0.7.2)
- **Reason**: splitting the single-source table to satisfy a line count is the worst available
  trade, and deleting the prose removes exactly what a contributor adding a route needs at the point
  of the table. The guard did its job — it noticed — and debt that is written down and dated is not
  the same failure as debt that is invisible.

# v0.7.3 — the store and engine split

## 88. Mixins over a thin annotated base, with sibling inheritance where a mixin calls a sibling

- **Decision**: mixins on an annotation-only base; a mixin calling a sibling **inherits the
  sibling**. Measured: type checker clean, and all nine moved bodies hash **identically**. (v0.7.3)
- **Reason**: free functions plus delegating one-liners would rewrite all 109 bodies and make the
  method-hash parity proof impossible to state. The amendment is forced by measurement — an
  annotation-only base produced exactly four errors and only six methods cross a mixin boundary, so
  it costs **two** edges. Declaring those signatures on the base needs stub bodies, and a stub that
  silently resolves instead of the real method is a defect whose failure mode is a no-op write.

## 89. `main.py` stays a module; the engine gets the same mechanism

- **Decision**: a base declaring the attributes the mixins touch. Measured: clean, with **no**
  method declaration needed at all. (v0.7.3)
- **Reason**: `python -m netcorenoc.main` is the documented way to run the correlator — the README,
  Makefile, Dockerfile and compose file all print it. A package would change the semantics of the
  one command every operator types, which is a behaviour change wearing a structural hat.

## 90. `maintenance()` does not leave the engine, against both documents' module tables

- **Decision**: it stays, at 28 lines. (v0.7.3)
- **Reason**: a method touching the batch lock or the ingest path does not leave, and that outranks
  the module table. Both triggers fire on this one and nothing else: it takes the *same* lock object
  the batch commit takes, and calls a must-stay method. A reviewer asking *"what closes a situation,
  and under which lock?"* must not have to follow an import. Keeping it also removes the only call
  pointing from a mixin back into the engine, which is what lets the base stay a pure declaration
  site.

## 91. `COHESION_EXEMPT` — "cohesive by design" is not "unfinished"

- **Decision**: a second list, module → the invariant that forbids splitting it, with five
  constraints each enforced by its own test — the reason must cite an invariant **by name**, a
  module may be in one list or the other, entries carry **no owner and no date**, an exempt module
  may not grow, and at most two entries may exist. (v0.7.3)
- **Reason**: the debt allowlist means *"too big, will be fixed by release N"*. `engine.py` will
  never be fixed, because there is nothing to fix. Filing it as debt would put a promise in CI
  nobody intends to keep, and the first time the date slipped the honest response would be to move
  it — which is how a ratchet becomes a comment. The absence of an owner is the semantic difference,
  and a test asserts it.

## 92. The layer rule gets a test, seven releases after it got a paragraph

- **Decision**: parse every module's imports and enforce the map, with the exemption list **empty**.
  (v0.7.3)
- **Reason**: a rule with no test is a rule that gets noticed two releases late — which is exactly
  what happened. The exemption list exists so a future upward import is a *visible, arguable diff*
  rather than a silent regression, and it is empty on arrival, which is the only state that makes
  the guard mean what it says.

# v0.7.4 — the resequencing and the documentation guard

## 93. v0.8.0 is the operator-feedback dataset; customer models move down the chain

- **Decision**: v0.8.0 is the dataset; customer models move behind the framework they plug into —
  v0.16.0 after #184 and #202. (v0.7.4)
- **Reason**: the feedback click is the only source of human labels, and every later step consumes
  it. Nothing downstream can be built — or honestly evaluated — before the labels exist and their
  bias is measured. An unnamed *"later"* is not a decision, and the status quo was the defect.

## 94. The documentation-consistency guard: a claim form, and a line between live docs and records

- **Decision**: one release table as the single source of truth; a machine-readable marker for what
  a release *is*; the existing tag convention for what an *element* is planned for; and a document
  making a claim may only tag elements for its own release. (v0.7.4)
- **Reason**: a prose-scanning guard fires on prose and misses claims, so it gets deleted. A marked
  form is checkable without reading English, and putting the truth in one table makes a disagreement
  arithmetic rather than interpretation. A narrow enumerated check is kept as the **belt** and
  labelled as such, because the failure that actually happened was in untagged prose.
- **The exclusion of records is the guard's biggest risk**, so the excluded set is itself asserted
  by a test rather than merely defined.
- **The first version was wrong, and that is recorded rather than fixed silently**: scanning raw
  lines caught 11 occurrences in 5 files and **missed 7 of the 11 enumerated phrasings**. A guard
  that catches less than the enumeration it was built from is not yet the guard.

## 95. `shaping.py` is three parts, not two — the binding document is corrected in place

- **Decision**: fields, scope, and projections, with the architecture document superseded **in
  place** by a dated note. (v0.7.4)
- **Reason**: the projections are not a third *axis*; they are the **consumer** of the other two.
  Either two-way split would put response-body construction inside the module that owns the scope
  decision, or scope handling inside the module that owns field rules. A binding document that turns
  out to be wrong is worth more corrected than obeyed.

## 96. `rbac/` re-exports by identity, not by equality

- **Decision**: assert identity for eight tables, plus a second test that no other module under the
  package binds those names. (v0.7.4)
- **Reason**: equality is not the property that matters; *identity* is. Only one object can be the
  authority, and only an identity assertion says so. Both tests were **shown to fail against a
  deliberately-copying `__init__.py`** before being accepted — a guard installed green has not been
  shown to work.

## 97. `varbind_accum.py` is engine layer, and the shared constants move with the classes

- **Decision**: engine, not cross-cutting; four constants move, and the old module imports them
  back. (v0.7.4)
- **Reason**: cross-cutting means *no layer's private concern; every layer's concern*, and an
  accumulator for varbind statistics is a domain concept with one consumer — classifying it
  cross-cutting would have failed the *cross-cutting imports only cross-cutting* check, which is
  what the guard is for. The constants move because leaving them would create a circular import:
  **the import graph decides rather than taste.**

# v0.7.5 — the feedback acquisition path

## 98. The declaration gate refuses unknown route shapes; it does not learn to walk them

- **Decision**: an exact-type allowlist of the two known shapes; anything else raises, naming its
  module and class. (v0.7.5)
- **Reason**: teaching the gate to walk new shapes rebuilds the defect one level down — every
  attribute it needs is an undocumented framework internal, so the guard's correctness would again
  rest on a dependency's private representation. A fix written to the reported mechanism would have
  left four shapes open. Refusing needs to know nothing about what the new object *is*; exact-type
  rather than `isinstance`, which would admit any future subclass unexamined.

## 99. The UI changes are verified by source inspection plus a written manual protocol

- **Decision**: no JavaScript runtime; a written, executed manual verification instead. (v0.7.5)
- **Reason**: adding one would be the largest dependency decision since v0.2.0, taken inside a patch
  release, to test three lines — and the build container happened to carry `node` while CI and a
  maintainer's machine did not, so a test written against it would be green only on the machine it
  ran on, which is worse than no test. **Honesty about what a test proves outranks a green suite.**
  Superseded in v0.12.0 by #167.

## 100. The documentation guard's inline-code strip is dropped, not narrowed

- **Decision**: remove the regex. (v0.7.5)
- **Reason**: the docstring claimed the strip was what made the convention work. The convention is
  the **opposite**: the backticked form is *the* way to tag an element, so the strip did not filter
  historical mentions, it filtered live ones. **Measured: 15 of 48 tags visible, 31 %**, with five
  of the eight tag-carrying documents entirely invisible — including the release's own
  specification. The guard written to stop the repository contradicting itself contained that
  contradiction.

## 101. The framework is not pinned to an upper bound; the representation change is detected instead

- **Decision**: detect, do not pin. (v0.7.5)
- **Reason**: a pin freezes a representation; the test **notices** when it changes, and that is the
  guarantee that was missing — a pinned project upgrading a year later meets the identical silent
  widening the moment it lifts the pin. Detection also fails on the day of the upgrade, naming the
  new class, which is when the information is worth most. **The honest limit**: it detects a change
  in the *shapes* produced, not in what an existing shape *means*. Still open.

# v0.8.0 — the operator-feedback dataset

## 103. The imitation-trap invariant is expressed structurally, not only in prose

- **Decision**: capture the machine's decision, and make reaching for it as a training target a
  deliberate act rather than an autocomplete. (v0.8.0)
- **Reason**: dropping it destroys real information the promotion comparison needs, and would be
  capture-side censoring in the release built to end censoring. Prose alone had already failed once.
  **The friction is the mechanism.**

## 104. The server-side membership record is a child table, written from the server's own state

- **Decision**: a child table, written from the server's state at verdict time, always.
  Client-reported membership is a **separate, optional, untrusted** half. (v0.8.0)
- **Reason**: a digest proves that something changed and cannot say what it was — and after a merge
  there is nothing left to compare it *against*. A list in a column makes the only useful query a
  string scan. The divergence between the two halves is a metric, not an error.

## 105. The alarm-observation row is written per activation, not per trap

- **Decision**: per activation. (v0.8.0)
- **Reason**: measured — 3 159 traps produced 2 256 activations, a ratio of **0.7142**, agreeing
  with the harness's independently computed 0.7156. The 903 extra rows would be re-fires that **by
  construction never reached the scorer**, so no pair row could reference them: a 40 % increase in
  write volume on the ingest path, inside the batch lock, buying rows nothing can join to.

## 106. An empty method set is refused, not defaulted and not skipped

- **Decision**: refuse. (v0.8.0)
- **Reason**: defaulting to all verbs is superficially more precise and worse — it invents a
  declaration requirement for seven verbs nobody wrote, so the natural fix is to declare all seven,
  turning a mistake into seven authorizations. It also encodes an assumption about the framework's
  dispatch, the unpinned-internal dependency #101 recorded as the mechanism by which this gate
  regressed once. Refusing assumes nothing.

## 107. One pair table with a lifecycle column, not two tables — chosen against the measurement

- **Measured**: two tables won every operation — 21.52 vs 23.92 MB, promotion 12.57 vs 18.42 ms,
  query 0.06 vs 0.44 ms, deletion 297 vs 326 ms.
- **Decision**: **one table**, against the measurement. (v0.8.0)
- **Reason**: a pair row references two observation rows. With two tables, promotion must either
  preserve ids across four independently-autoincrementing tables or **rewrite every reference as it
  moves** — a correctness hazard on the per-label path whose failure mode is a dataset row silently
  pointing at the wrong observation. With one table **nothing moves**. A correctness hazard on the
  path that produces the release's entire output is not worth 29 ms.

## 108. The engine's cohesion ceiling rises 542 → 580, and a new guard pays for it

- **Decision**: raise it, and add two tests — that **no SQL statement and no dataset table** appears
  in the engine, and that the capture module is the one that grew. (v0.8.0)
- **Reason**: shrinking the call site to satisfy a number is the inverse of what the guard is for.
  Before: *the engine may not exceed 542 lines.* After: *it may not exceed 580 **and may contain no
  persistence logic at all***. The second is strictly stronger — the first was satisfiable by a file
  full of SQL — and was verified non-vacuous by injecting an `INSERT` and watching the guard go red.
  A ceiling that rises with a new structural guard attached is a ratchet moving forward.

# v0.8.1 — the dataset's lifecycle

## 109. The F44 fix retains the labelled `situation` row, because the foreign key is restricting

- **Decision**: retain the row itself, not its members and not its links. (v0.8.1)
- **Reason**: a migration is forbidden in a patch and would weaken the constraint that made the
  defect *detectable*. Retaining everything keeps a labelled storm's 501 member rows forever,
  turning a data-loss fix into a disk-growth bug. **One row per label** is bounded by the rarest
  event in the system and keeps the label interpretable.

## 110. The training tier selects; it does not delete

- **Decision**: the training window is a `WHERE` clause, not a `DELETE`. (v0.8.1)
- **Reason**: a training-retention *deletion* destroys evidence to express a **modelling
  preference**. Wanting to train on the last twelve months is a statement about *selection*, and
  nothing has to die for a model to ignore a row. It also keeps the choice **revisable** for a
  corpus four later releases will disagree about how to use.
- **Supersedes, in place and dated**, the earlier claim that the maintenance loop bounds *"the sink
  and nothing else"*.

## 111. Retention is persisted as one JSON value, not four keys

- **Decision**: one key holding the whole policy. (v0.8.1)
- **Reason**: the four values are **one policy with an invariant between them**. Per-key storage
  forces a choice, when one is unreadable, between mixing stored and default values — which can
  synthesise a policy **no operator ever set**, possibly one that deletes more than either — or
  discarding three valid values for one bad one. One key makes the unit of parsing the unit of
  policy.

## 112. The coverage denominator is the population the report can see evidence of

- **Decision**: the union of the situations the report can see evidence of. (v0.8.1)
- **Reason**: clamping hides the inconsistency, and a clamped 100 % is indistinguishable from a real
  one. Shrinking the numerator discards evidence to make an arithmetic property hold. With the union
  the numerator is a subset of the denominator **by construction**, so no clamp is needed.

## 113. `RetentionPolicy` moves to its own module, because the size guard required it

- **Decision**: a new module; every name re-exported, so **no import site anywhere else changed**.
  (v0.8.1)
- **Reason**: cutting the reasoning to fit is what #108 rejected, and the reasoning being cut is
  what a reviewer of a data-destroying policy most needs. The allowlist must stay empty and this is
  not debt. Raising a second ceiling in two releases is how a ratchet becomes a comment. The seam is
  real: a retention policy participates in no capture decision; it is passed *to* one.

# v0.9.0 — shadow mode

## 114. The evidentiary standard has a floor a deployment may raise and can never lower

- **Decision**: floors resolve as `max(project floor, deployment policy)`, absent by default.
  (v0.9.0)
- **Reason**: **the asymmetry is the whole argument** — *softening admits a bad model; hardening
  rejects a good one.* A rejected good model costs a release; an admitted bad one costs the
  operator's trust in every grouping the product makes afterwards, and no later fix recovers it. So
  the monotone direction is toward evidence, always. This is `ceiling ∩ granted` applied to evidence
  instead of authority.

## 115. The champion-agreement report is a sibling subcommand, not a section of the bias report

- **Decision**: its own subcommand and its own frozen expectation. (v0.9.0)
- **Reason**: the bias report is compared **byte-for-byte** against a frozen fixture, so adding a
  section would re-cut *both* fixtures on every future change to *either* and couple two independent
  gates into one. They answer different questions — the whole dataset versus the *labelled* subset —
  and a gate should go red for one reason. A route is refused because it would add HTTP surface to a
  scope bypass and could never be a byte-for-byte gate.

## 116. The challenger satisfies `LinkScorer` structurally, and lives in its own module

- **Decision**: a new module implementing the protocol; the default scorer gains nothing. (v0.9.0)
- **Reason**: subclassing inherits five parameters the challenger does not have and an arithmetic it
  must not reproduce; a registry is the plugin surface specified for a later release and would
  destroy what v0.6.0 paid for — that a second implementation needs **no edit to the package**.
  Implementing the protocol gets explainability, the fail-safe wrapper and a future pointer-move
  promotion for free rather than by promise.

## 118. Training runs in the maintenance loop, because no unlocked slow-loop point existed

- **Decision**: reuse the existing periodic loop; take the lock only to read the rows and to write
  the result, never for the fit. (v0.9.0)
- **Reason**: fitting under the store lock is forbidden — it is the *same* lock object the batch
  commit takes, so a two-second fit is a two-second ingestion stall. A separate task is a third
  supervisor entry and a second cadence for work that is already periodic. The maintenance loop is
  the *only* place in the periodic path where the lock is provably not held — a property a reviewer
  checks by reading twelve lines rather than by tracing a scheduler.

## 119. Both shadow mechanisms ship, because their disagreement is the measurement

- **Decision**: offline reconstruction **and** online shadow, and they are not alternatives.
  (v0.9.0)
- **Reason**: offline measures quality at no ingest cost and **cannot measure skew by construction**
  — recomputing from the stored features is tautologically consistent with them. Online measures
  real behaviour and says nothing about quality. **The divergence between them is the skew test**,
  and a non-zero rate means the quality figures in the same report describe features that were never
  served.

## 120. The per-operator cut is anonymised, and the identity never leaves the module

- **Decision**: aliases assigned inside the measuring module, so the reference never reaches the
  renderer. (v0.9.0)
- **Reason**: naming operators turns a bias measurement into a **per-employee performance report**,
  generated by a tool nobody was told would generate it, from data collected for another purpose.
  Dropping the cut discards the measurement the workstream exists to make — the *spread* across
  operators — which survives anonymisation intact.

## 121. `maintenance_loop` moves out of the engine; the base gains one declaration

- **Decision**: move the loop, keep `maintenance()` itself. (v0.9.0)
- **Reason**: raising the ceiling a second time in three releases is how a ratchet becomes a
  comment. This does not re-litigate #90 — that measurement was about `maintenance()`, and **it does
  stay**. The loop was kept beside it on the weaker ground of being *"six lines whose whole body
  calls maintenance"*, and that is no longer true: its body now sequences two activities with
  **different lock disciplines**.

## 122. The partition metrics move into the package; the harness re-exports them

- **Decision**: move them. Verified byte-identical `make eval` output before and after. (v0.9.0)
- **Reason**: a copy in each place is a **second implementation of one decision**, and the failure
  mode is specific — the two would agree until one was tuned, and the release's headline metric
  would then differ between the harness and the report with nothing to notice.

# v0.9.1 — the partial split

## 123. The operator marks *which* members do not belong: the exclusion set

- **Decision**: an exclusion set, not pairwise marking and not a full partition. (v0.9.1)
- **Reason**: measured against what one gesture yields. Pairwise yields **one** negative pair and is
  dominated at every bag size ≥ 3. A full partition asks a question the operator usually **cannot
  answer**, and an affordance demanding the unknown gets guessed at — **a guess recorded as an
  assertion is worse than no assertion**. On a nine-member bag with two marked, one click yields
  **fourteen** asserted negatives where today it yields none.

## 124. A partial split asserts `marked × rest` and **nothing else**

- **Decision**: `marked × rest` negatives, with the remainder recordable as a separate nullable
  assertion in which `NULL` means *not asserted*. (v0.9.1)
- **Reason**: inferring more is **fabrication**. An operator pulling two alarms out of a bag has not
  said the other seven belong together, nor that the two belong to each other, and either inference
  would be invisible in the data. A fourth verdict value is refused because **a partial split *is* a
  split**.
- **The arithmetic that makes "and nothing else" checkable**: for n = 9, m = 2 — 14 asserted, 22
  unasserted, 36 total, exactly `n(n−1)/2`. A test asserts it.

## 125. `penalize` acts on the assertion when there is one

- **Decision**: penalise the asserted pairs, not the whole bag. (v0.9.1)
- **Reason**: leaving it alone is the smaller diff and still wrong — the product would **collect a
  better signal and knowingly act on the worse one**, un-learning thirty-six pairs when the operator
  contradicted fourteen.

## 126. A verdict recorded through `close` is a **second acquisition channel**

- **Decision**: record the channel, and it is not optional; report per channel, never averaged.
  (v0.9.1)
- **Reason**: closing a situation **selects for resolved incidents** — a different population from
  spontaneous browsing. The failure mode is **retroactive**: two populations in one undifferentiated
  column destroy the bias characterisation for rows *already written*. A release that raises the
  labelling rate without recording which population it raised has **damaged the corpus while
  appearing to improve it**.

## 127. The gesture ships; the remainder assertion does not

- **Decision**: ship the exclusion checkboxes; leave the remainder assertion to the API and the
  schema. (v0.9.1)
- **Reason**: the card already renders the member table, so the exclusion is a selection on rows
  already on screen — no panel, no modal, no new file. The remainder assertion is not a property of
  a row, so it needs a control of its own, and that is a **second gesture**, which must not be
  manufactured to save a click.

## 128. The label row's children move to `store/feedback.py`

- **Decision**: move the four label-child methods to the module that already holds the label row.
  (v0.9.1)
- **Reason**: **the seam is one this codebase has already cut, one layer up** — capture runs per
  activation under the batch lock, the label runs per operator verdict on the HTTP write path. The
  store layer had the same two paths in one file.

## 129. `LabelContext`, and the bag resolution leaves the engine

- **Decision**: a frozen context collapsing four arguments, and the bag resolution moves with it.
  Net: the engine 580 → **569**. (v0.9.1)
- **Reason**: the context gives the two rules about a label's *contents* a place to live — dropping
  an exclusion that arrived on a `confirm`, and returning nothing when nothing was asserted. Both
  are decisions about what a label records, which is the label module's subject. The engine's
  exemption covers the *ingest path*, not code that happens to sit near it.

## 130. The close gesture is deferred; the contract and the channel ship

- **Decision**: ship the endpoint and the channel column; do not add the buttons. (v0.9.1)
- **Reason**: two more buttons would put **five** near-identical click targets in one row, two
  differing only in a trailing word, on the one path where a mis-click is not an annoyance but a
  **silently wrong label**. Repurposing an existing control is worse: an operator who has clicked
  Confirm a thousand times would start closing situations by doing it.

# v0.9.2 — the evidence boundary

## 131. Three tiers, and the sentence that decides which one a consumer may read

- **Decision**: *a quantity that describes the client may be derived from the client; a quantity
  that describes the evidence must be derived from the server's reconciliation; the reported set
  never reaches an arithmetic operator whose result is reported as a property of the network.*
  (v0.9.2)
- **Reason**: clamping is the fix that looks like the fix and is not — it turns `−60` into a number
  in range and leaves `+900`: thirty ghost marks on a sixty-member bag produce a plausible total
  from zero real assertions, and a clamp accepts every digit. Rejecting at the boundary would
  reintroduce the existence oracle F34 closed. The sentence also explains why `client_diverged` is
  *correct*: its subject is the client.

## 132. Both quantities are computed at write time and stored

- **Decision**: store both; reuse the scope object the perimeter already resolved. (v0.9.2)
- **Reason**: deriving one at read time gives two quantities belonging to **the same assertion**
  different availability profiles, and every consumer for the rest of the project's life would have
  to know which is which. A second scope resolution is a second answer that can drift.

## 133. What may be backfilled, and what is `NULL` forever

- **Decision**: **derivation may be backfilled; fabrication may not.** Recomputing from evidence
  already stored is derivation; inventing a quantity whose input is gone is fabrication, and must be
  `NULL` — counted and reported as unknown, **never assumed zero**. (v0.9.2)

## 134. The drift check reports; it does not correct

- **Decision**: report the stored value, the recomputed value and the difference. (v0.9.2)
- **Reason**: a disagreement means a **write path is broken**, and correcting it destroys the
  evidence of that. The counterfactual settles it: had this existed a release earlier as a
  corrector, F46 would have been *invisible* — every hostile row quietly repaired, the reports
  looking right, the write path staying broken indefinitely.

## 135. A truncated assertion is its own population, not a denominator

- **Decision**: report it separately. (v0.9.2)
- **Reason**: discarding it destroys evidence; folding it in lets a known-incomplete count
  contribute to a quantity that may become a threshold — the whole failure this release repairs, in
  a smaller font. Separate reporting lets the next release decide, in advance, whether a floor is
  expressed over all rows or over untruncated ones.

## 136. The identity test becomes a property test, because the old one could not fail

- **Decision**: a **deterministic** property test over an enumerated range reaching the degenerate
  cases, asserting the bounds, **every component ≥ 0**, and the sum. No RNG, so a failure names one
  case. (v0.9.2)
- **The half that matters**: component non-negativity is what discriminates the impossible case;
  **the sum alone cannot fail**, and the docstring says so in those words. But non-negativity is
  **necessary and not sufficient** — at `n = 60, m = 30` every component is non-negative and the
  identity closes while the label asserts nothing at all. Only the intersection discriminates that.

## 137. `redacted_member_count` becomes `hidden_member_ids` — one read, one answer

- **Decision**: return the set once and derive both facts from it. (v0.9.2)
- **Reason**: two reads are two answers that can drift. A label whose two scope facts disagreed
  would be worse than one recording neither, because a reader would have no way to tell which half
  was wrong.

## 138. The drift check reports through the warning channel, and writes no audit row

- **Decision**: the operator-warning channel plus the bias report. **No new action in the frozen
  catalog.** (v0.9.2)
- **Reason**: the catalog records **events** — something a principal did, or a behaviour that
  changed. A drift *detection* changes no behaviour and no principal did it. Durability, the only
  thing an audit row would add, is better provided by the report, which re-derives the count on
  every run.

## 139. Two modules split at the 400-line guard, rather than the guard raised

- **Decision**: split on the reader/renderer seam and on the **subject** seam — what capture *cost*
  versus what an operator *said*. (v0.9.2)

# v0.10.0 — the honest judge

## 140. F48 is issued without a corrective release, and the argument is written down

- **Decision**: issue the finding; cut no patch release. (v0.10.0)
- **Reason**: **F48 requires no production change** — the shipped code carries the predicate
  everywhere and every number is correct; what is missing is a *demonstration*, not a *fix*. A
  release exists so an operator can *obtain* something, and there is nothing here to obtain. Cutting
  one would ship an unchanged appliance under a new number and devalue the four insertions that
  carried a repair.

## 142. The plan's detection threshold is not reproduced, and neither side is adjusted

- **Decision**: record the disagreement, adjust neither. (v0.10.0)
- **Reason**: fitting the closed form to the table is the same error as fitting a model to a test
  set, one level down, and would destroy the form's only value — that it was derived independently.
  The plan is hash-guarded so it could not be edited in any case, and **that constraint is the
  mechanism working rather than an obstacle**.

## 145. The seal is designed before the estimator, and its unreadability is structural

- **Decision**: build the seal first, the estimator second — the phase ordering is part of the
  decision. (v0.10.0)
- **Reason**: retrofitting isolation onto an estimator that already holds a store handle is how a
  structural guarantee decays into a convention. Building the seal first means the estimator is
  written against an interface that never offered the sealed ids, so reading them is not a rule it
  must obey but a thing it **cannot express**.

## 147. The seal refuses a second construction at the schema, not at the caller

- **Decision**: a constant column with `UNIQUE` and a `CHECK`, and a constructor that **inserts
  without checking first**. (v0.10.0)
- **Reason**: check-then-act is a race, and more importantly a rule living in whichever caller
  remembered it. The refusal must hold against a method written next year and against somebody at a
  `sqlite3` prompt, because the failure mode is not an accident: **a seal that can be rebuilt is a
  seal that can be rebuilt *after* seeing a result.** The test re-cuts against a **larger** corpus,
  so a silent re-derivation shows as a changed membership rather than as a no-op.

## 148. The seal's access log is not the audit log

- **Decision**: a separate table with its own append-only triggers, logging **refusals too**.
  (v0.10.0)
- **Reason**: the audit log records **operator** actions reachable from HTTP; nothing about the seal
  is, and no principal performs it. The two answer different questions: *who touched this appliance*
  versus *how many times has this analysis looked at its own answer*. A log of successful reads
  answers *"how often was the holdout spent"* and not *"how often did somebody try"* — and the
  second is what a reviewer of a four-release tuning loop needs.

## 149. The isolation guard forbids reaching the membership, not importing the module

- **The first version failed, and the failure was correct.** Every holdout number printed must carry
  its query count, so the report must reach the seal's *state*; forbidding the import would have
  moved the query count out of the report — a weaker outcome wearing a stronger rule.
- **Decision**: the estimator may not import the module at all, and **exactly one function in the
  package may call the one expression that returns the membership**, asserted by AST. (v0.10.0)
- **Reason**: the summary object *cannot* carry the membership. The report therefore holds the
  module, prints the count, and still has no way to obtain the ids — **stronger than an import
  ban**, because it constrains what can be *obtained* rather than what can be *named*. A third
  guard's first draft counted the module's own **docstring** as a read; a scan that cannot tell
  prose from SQL reports the module that is correct.

## 150. `shadow_eval.py` is split on the admission seam, not at the line counter

- **Decision**: a new module carrying admission and its verdict. (v0.10.0)
- **Reason**: it is the seam that already existed. One module answers *how good is this model*;
  admission answers *is it allowed to be measured at all* — asked **first**, with a different
  consequence: a model that fails admission does not get a bad score, it gets **no score**.

# v0.10.1 — the corrections

## 154. The detection threshold was pessimistic, not the plan optimistic — superseding #142

- **Supersedes #142**, which stays exactly as written: a correction to an append-only ledger is an
  addition, and a project whose entries can be edited has entries nobody can cite. (v0.10.1)
- **What the measurement shows**: the closed form gave **both** arms the base rate's variance, where
  the second arm has far smaller variance exactly in the small-`n` regime — so it was
  **pessimistic**, the opposite of #142's conclusion. At `n = 37` the correct value is 0.238, not
  0.298. #142's Monte-Carlo agreed with the error because it shared the assumption: **two methods
  that share an assumption are not two methods.**
- **Decision**: repair the implementation, leave the plan, and **replace an argument with a test** —
  a search that simulates two binomials and shares no arithmetic with the closed form. **The next
  disagreement is detected, not argued.** A *lower* threshold makes the comparison easier, so no
  verdict changes.

## 155. `agreement.py` is split rather than exempted, and the seam a finding created

- **Decision**: split into what is measured over a set of bags, and what a bag *is*. (v0.10.1)
- **Reason**: raising a guard to fit a corrective release is something this project has never done,
  and a release about repairing guards is the worst place to start. **The finding is what made the
  seam load-bearing**: before it, incident identity was a `COALESCE` in a select list and there was
  nothing to own. Three names stay importable from the old module, because a split is not a reason
  to move a caller's import.

## 158. The cycle walk is bounded, and the mutation ledger found it by hanging

- **Decision**: bound the walk, with a direct test and a control at the bound. (v0.10.1)
- **Reason**: trusting the invariant is the reading this project's own guidance warns against — *ask
  what value of its inputs would make it false*. Here there **is** one, a single token away, in the
  module whose entire subject is merge chains the schema does not forbid. Raising instead
  contradicts the module's stated posture that a corrupt chain is a fact to report, not an error
  that stops an offline report.

## 159. The coverage figure has a band, and it is reported rather than removed

- **The cause is exact**: the receiver's fuzz properties feed random bytes to the BER decoder with
  no derandomisation, so which malformed-datagram branches get exercised varies. **Nothing else in
  the suite drifts at all.**
- **Decision**: report the band — `96.10 %–96.21 %` over two runs, ±0.11 points, with the receiver
  named as the whole of it. (v0.10.1)
- **Reason**: derandomising trades **a real fuzzer for a stable number** — the value of random bytes
  against a BER decoder is that it tries inputs nobody thought of. Excluding the module hides the
  variance instead of measuring it, and the receiver is the ingest path.

# v0.11.0 — champion/challenger

## 160. Three tables, three responsibilities: the artefact, the event, and the retune

- **The three refutations of reusing the existing table, independent of each other**: its columns
  are the additive scorer's, all `NOT NULL`; a fitted challenger is **rejected by the validator** in
  four places, and the threshold cannot be negotiated because `0.0` means *"link everything"* to one
  kind and *"the neutral point"* to the other — **the same number means opposite things**; and a
  provenance column would be `NULL` on every manual retune, meaning both *"a human retuned this"*
  and *"the provenance is missing"*.
- **Decision**: three tables. (v0.11.0)
- **Reason**: the artefact and the event have different cardinalities and lifetimes — one model
  version may be **proposed many times and refused many times**, and a refused promotion must leave
  a row.

## 161. The parameters are a canonical JSON document with a per-kind validator, not typed columns

- **Decision**: one document column, one hash, one validator per kind. (v0.11.0)
- **Reason for rejecting typed columns**: **one migration per scorer kind, forever** — a schema
  requiring a migration to learn a new kind has put the release cadence inside the database.
- **Reason for rejecting "the fail-safe wrapper will catch it", the part a build gets wrong**: the
  wrapper catches an **exception at score time**, not a **parameter set that scores without raising
  and destroys grouping** — an all-zero weight vector raises nothing, returns a finite score and a
  full term breakdown, and gives every pair the identical logit while every guard stays green. **A
  payload validator without degeneracy rules is a type check wearing a safety check's name.** The
  document is **not** a plugin surface: no adapter column, no registry, no entry point.

## 162. The audit catalog reopens for exactly the actions this release makes possible

- **Decision**: promotion applied, promotion refused, and — because this release makes the seal
  **spendable for the first time** — seal construction and seal spend. (v0.11.0)
- **Reason**: a promotion is a governed operator act with a before and an after; recording it
  elsewhere would make the swap the one admin action not hash-chained. Opening it wider is refused
  on the project's own rule — **ambiguity about scope resolves to the smaller theme** — and a
  release that closed unrelated gaps because it had the file open would be sizing its work by
  convenience.

## 163. No UI in v0.11.0, and the reason is a measured defect rather than a preference

- **Decision**: not a button, not a field, not a string. (v0.11.0)
- **Reason, and the halves compound**: the audit catalog is reopening in the same release, so
  changing the frozen record *and* the surface a human acts through means a defect in either is
  diagnosed against a moved reference. And **the v0.7.5 defect is the most expensive in this
  project's history — a click gesture in a UI no test executes.** A mis-click that swaps the
  correlator is that failure with a larger consequence: the earlier one lost annotations, this one
  changes every subsequent grouping.

## 164. The magnitude bound is 25.0, and here is the arithmetic that chose it

- **The arithmetic, computed rather than recalled**: every feature lives in a range of width at most
  1, so a coefficient of magnitude `c` moves the logit by at most `c`. At `|z| ≈ 9.2` the
  probability is within `1e-4` of its limit and the slope has fallen three orders of magnitude — one
  feature moving across its full range has taken the decision from *certain* to *certain the other
  way*. **That is where a term stops meaning *this much evidence* and starts meaning *this is a
  switch*.**
- **Decision**: 25.0. (v0.11.0)
- **Reason**: a bound at the floating-point limit refuses nothing a fit would plausibly produce. A
  tight bound is worse: a genuinely strong learned effect *should* saturate, and refusing it would
  encode a prior about the network this project has not measured. What 25.0 refuses is the
  **runaway** regime — unpenalised logistic regression on separable data has no finite solution, so
  a diverged fit does not arrive at 30, it arrives at 400.

## 165. `evaluation_folds.py` is split out, by size, onto a real seam

- **Decision**: split. (v0.11.0)
- **Reason**: trimming docstrings was tried first and abandoned honestly — the module reached 415,
  still over, and going further would have meant deleting *claims*. **Deleting the reasoning to
  satisfy the size guard is the size guard doing harm.** The two halves answer to different
  specifications and were built in different phases against different gates. **Size first, and the
  seam it landed on happened to be real.** No abstraction is introduced: the same two functions, one
  import, no registry.

# v0.12.0 — the instrument

## 166. The harness's Node requirement is a rule, not a pinned version

- **Decision**: a floor, with the reference target being *the Active LTS line at the time of the
  release*. (v0.12.0)
- **Reason**: three runtimes must all work — CI, the flake's dev shell, and a maintainer's machine —
  and #99 recorded the failure mode of writing a test against whatever the build container happened
  to have. A harness pinned to an exact version is one the build environment cannot run, and its
  failure would be a **skip**, the most dangerous outcome available to this release.

## 167. A JavaScript runtime enters the test tree, and it brings no npm — superseding #99

- **Decision**: a hand-written DOM under `node:vm`. #99 is superseded **only** on whether a
  JavaScript runtime may exist in the *test* tree. (v0.12.0)
- **Reason**: source inspection is what #99 itself scheduled for replacement, and the cost was
  measured — an `app.js` no JavaScript engine can parse left all 1302 tests green. **Every
  off-the-shelf harness requires `npm install`**, and that is the whole argument: a harness needing
  a package manager puts a `package.json` and a `node_modules/` in a tree whose constitution forbids
  them, and makes the harness depend on a network fetch. A harness that cannot install is a harness
  that **skips**.

## 168. The characterisation boundary: invariants only, and the text guard is kept beside the behavioural one

- **Decision**: capture five properties a replacement must honour, and no layout assertion; keep the
  older text guard beside the new behavioural one. (v0.12.0)
- **Reason**: a test asserting a CSS class describes what is about to be deleted, and would have to
  be *edited* during the rewrite — when a guard is least trustworthy. The behavioural guard is
  **stronger** (it cannot pass by matching nothing) but **skippable**, because it needs Node;
  deleting the text guard would mean that on a machine without Node the capability map has no guard
  at all. They fail for different reasons, which is the reason to keep both.

## 170. Archetypes are deferred and the draft is retagged, not deleted

- **Decision**: archetypes move down the chain. (v0.12.0)
- **Reason**: per-archetype weights mean splitting an already-insufficient corpus `k` ways. **A
  corpus that cannot decide one comparison cannot decide `k` of them, and dividing it makes every
  arm worse.** That is the measurement four consecutive releases returned, not a scheduling
  preference. Deleting the draft is refused because its analysis is *correct* and starts from
  exactly this fact.

## 171. The UI release vendors one ESM micro-framework, and the recommendation is Preact + htm

- **Decision**: recommend it; **this release vendors nothing and writes no framework code.**
  (v0.12.0)
- **Reason**: a build step would require reopening the constitution, which a UI release does not get
  to do, and continuing by hand produces another 50 KB without structure. Vendoring asks for
  **nothing new** — the existing vendored asset is five times the console's size and already ships
  under a pinned digest. **htm needs no compile step**, so the source a maintainer edits is the
  source the browser runs, which is the actual content of principle 6.

## 172. Theme persistence goes to a cookie, not `localStorage`

- **Decision**: a cookie carrying a theme name from a closed set and nothing else. (v0.12.0)
- **Reason**: `localStorage` is not available — the F2 guard's value comes from being an absolute,
  and that shape stops working the moment it acquires a carve-out. A server-side preference is
  correct and too expensive for a display setting. An unrecognised value falls back to the system
  preference, and the cookie is **not** `HttpOnly`, which is why it may never carry anything whose
  disclosure matters.

# v0.13.0 — the UI

## 173. The situation card keeps the held-card behaviour; the reconciler is a roadmap line

- **What measurement changed**: the renderer's diff **already** gives the property the gesture
  invariant asserts — a button node is object-identical across two re-renders and stays connected.
- **Decision**: hold the **payload** of an expanded card, count the updates withheld, release both
  on collapse. (v0.13.0)
- **Reason**: relying on node identity is the trap. **Node identity is not meaning identity.** An
  operator who has ticked members 2 and 4 is asserting something about *those two alarms*; if an
  update re-members the situation underneath them, every DOM node survives and the marks now refer
  to alarms the operator never saw. Freezing the payload freezes the thing the operator is actually
  judging.

## 174. The framework is vendored as two assets, not one

- **Decision**: two upstream files, each with its version in the filename and its own digest.
  (v0.13.0)
- **Reason**: a combined bundle is two packages at versions the filename cannot state — the
  standalone build pins a renderer four years older than its own version number. A locally-built
  bundle matches no upstream release, so the checksum would pin only *our* build.

## 175. The UI becomes an ES module graph, and the static allowlist enumerates every module

- **Decision**: keep the compile-time allowlist; add a test that the set on disk and the set in the
  allowlist are **equal in both directions**. (v0.13.0)
- **Reason**: serving a directory is a path-traversal surface and makes *"what does this appliance
  serve?"* unanswerable from the code — deleting a deny-by-default property to save typing.

## 176. Routing resolves capability before construction, which is F53's structural repair

- **Decision**: the router returns a **decision**, and only a `view` decision is ever turned into a
  mounted component — rejecting both a check at the top of each of the 17 view loaders and a single
  check in the router before dispatch. (v0.13.0)
- **Reason**: a check is 17 chances to forget, or one thing a later refactor can reorder; a decision
  makes the refusal a *different component*, so the real one is never constructed, its
  `componentDidMount` never runs, and there is no request to suppress. **The zero is a decision, not
  a dereference.** There is exactly one call site that mounts a decision (`shell.js`); a second
  would be a second authorisation surface, which is the shape of F53.
- **Restored in v0.15.1** (#215): v0.15.0 deleted this entry on a measurement of what the tree
  cites, and the instrument could not see the one citation — an f-string in
  `tests/test_security_ui.py`. Deleting it was therefore outside #201's own rule.

## 178. The hardening-only class is enforced where a write path exists, and named where none does

- **What measurement changed**: **most hardening-only values have no write path at all** — they are
  module constants nothing in the API can set. The scorer's degeneracy bounds are the exception.
- **Decision**: enforce where a write path exists; render the rest as facts with the reason.
  (v0.13.0)
- **Reason**: persisting the sufficiency floors changes the promotion gate's inputs — evidence-chain
  work needing a route, a capability and an audit decision a UI release has no reason to add. A
  control that *appears* to harden the appliance and does nothing is the empty placeholder in its
  most damaging form.

## 179. `RuntimeConfig` does not grow; the config route reports precedence instead

- **Decision**: report the three columns from the existing route. (v0.13.0)
- **Reason**: every addition to the live-reloadable holder is a live-reload path in a running
  receiver. Reporting adds no route, no capability, no audit action and no migration.

## 180. The accessibility floor is met and the graph is explicitly excluded

- **Decision**: meet the floor for the whole console; give the graph and the timeline a label and a
  **text equivalent** rather than ARIA semantics. (v0.13.0)
- **Reason for the exclusion**: an accessible force-directed graph is genuine work, and doing it
  badly produces a worse experience than a clear pointer to the text equivalent. **An accessibility
  claim that overstates is worse than none.**

## 182. A UI release gets one pass with eyes on it, and that pass is not automated

- **What happened**: with all 1428 tests green, a real-browser pass found **six defects on screen**
  — five template whitespace collapses and one blank cell in the table whose entire purpose is to
  explain why a setting has the value it has. **The harness dumps an identical, correct tree in all
  six cases.**
- **The class**: *the harness cannot see whitespace, and it cannot see emptiness.* Both are
  properties of what is **painted**; a test reading `textContent` reads what was **written**.
- **Decision**: a release that changes the UI gets **one pass in a real browser before it ships**,
  recorded with what was driven **and what was not**. Explicitly not in `make qa`, not in CI; the
  driver lives outside the repository. (v0.13.0)
- **Reason**: a browser in the test suite is a build-adjacent dependency principle 6 forbids, and it
  is the wrong instrument — what caught these six was *reading the screen*, and an automated pass
  asserts only what someone already thought to assert.

# v0.14.0 — the model family

## 183. Tree ensembles run in process; the ONNX-door sentence is superseded, not edited

- **What measurement changed**: nothing, because nothing needed to be. The premise is true and **the
  conclusion does not follow from it.** Principle 5 forbids *dependencies*, not *implementations* —
  and a CART over three continuous features is arithmetic, exactly as v0.9.0 argued of logistic
  regression. The sentence read a *packaging* constraint out of a premise about *packages*.
- **Decision**: supersede by reference; do not edit the original. (v0.14.0)
- **Reason**: editing falsifies the record. A reader who finds the original claim cited in a
  document from three releases ago must be able to find the original claim.

## 184. The chain is resequenced: the model family first, the cartridge after

- **What measurement changed**: `seal.spend()` has existed since v0.10.0 with a query count of **0**
  — not by discipline, but because the branch that calls it is unreachable on this corpus.
  Reproduced with a control corpus returning non-zero through the same code, so the zeros are
  properties of the corpus rather than of the query. **The project has never observed a promotion
  happen.**
- **Decision**: the model family first. (v0.14.0)
- **Reason**: shipping the cartridge alongside four new model kinds puts two unrelated risks in one
  release, where a failure in either contaminates the evidence for the other. **Driving the chain
  end to end costs no new process, no new dependency and no new trust surface**, and it means the
  cartridge arrives at a gate that has been watched to open.

## 185. Three model kinds ship in process, in pure Python; linear regression is refused

- **Decision**: `tree`, `forest` and `gradient_boosting`. (v0.14.0)
- **Reason**: one tree alone would leave the interesting half of #183's claim untested — the point
  is that an *ensemble* needs no cartridge, and a single tree exercises neither the ensemble path,
  nor the seed, nor the shrinkage.

## 186. `LinkScore` gains `basis` and `base_value`: a minor contract bump

- **Decision**: two optional, defaulted fields. (v0.14.0)
- **Reason**: writing a Shapley value into a field called `weight` is a lie in the field's own name,
  and synthesising one is worse — a *plausible* number nobody can detect as wrong. Changing the
  field's type is a **major** bump under #49. Two optional fields make *"does `weight` mean anything
  here?"* a question the data answers rather than a convention a reader has to know.

## 187. Every kind owns its degeneracy rules; the dispatch module owns the bounds

- **Decision**: rules beside their model, bounds passed in as arguments. (v0.14.0)
- **Reason**: keeping every rule in the dispatch module recreates the problem one file over. Moving
  them keeps the validation entry point the **single validation point** — a rule is unreachable
  except through it, which is the property that mattered, and it was never *"the rules are textually
  inside that function"*.

## 188. `forest` carries a seed, and the seed is inside `params_document`

- **Decision**: a seed in the document (and therefore in the fingerprint), with the draw a **pure
  function** rather than a stream. (v0.14.0)
- **Reason, in three parts**: two forests from the same rows with different seeds are different
  models, so a seed outside the document would let them share a fingerprint; a function has no state
  to advance, so a bag cannot depend on how many calls preceded it, which is why a resumed fit
  cannot silently differ; and **both halves are tested** — same seed byte-identical, *different*
  seeds differ — because a test of the first alone passes against an implementation that ignores the
  seed entirely.

## 189. The boosted kind is named `gradient_boosting`, never `xgboost`

- **Decision**: `gradient_boosting`. (v0.14.0)
- **Reason**: XGBoost is a **specific algorithm** and also a project name; what ships is first-order
  boosting with squared loss and constant shrinkage. A row whose kind read `xgboost` would put a
  false claim in the model registry and, through the promotion action, in the **audit log** — whose
  entire value is that what it says happened, happened. A naming convenience is not worth spending
  that.

## 190. Attribution is exact marginal Shapley, tabulated per cell at registration

- **What the plan's cost sentence gets wrong**: it says marginal values *"cost eight evaluations"*.
  Against a 256-row background they cost **1 536**, which at up to a hundred pairs per activation is
  tens of milliseconds per trap on the ingest path. The plan is ratified and **is not edited**; the
  discrepancy is carried forward as an opinion for the next release.
- **Decision**: precompute, do not approximate. (v0.14.0)
- **Reason**: approximating changes the registered method to fit an implementation budget — the
  analysis-plan analogue of moving a floor after seeing the data. Precomputing changes nothing about
  the numbers: Shapley is **linear in the model**, and a tree is **constant on the cells its own
  thresholds cut**, so each cell's contributions are computed once and scoring is three binary
  searches.

## 191. `scoring.py` splits: the contract moves to `scorer_contract.py`

- **Decision**: split. (v0.14.0)
- **Reason**: trimming buys one release and pays for it by deleting the reasoning that makes the
  module readable; exempting spends the cohesion escape hatch on a module that has an obvious split
  — no invariant requires the contract and the default implementation to share a file. The
  dependency runs one way and cannot cycle.

## 192. The feature vocabulary moves out of `challenger.py` into the contract

- **Decision**: move the three names; re-export them. (v0.14.0)
- **Reason**: the guard exists to keep a **shadow model** off the champion path, and it fired on a
  module that wanted two constants and a pure function. Widening its allowlist would say
  *"attribution is part of shadow mode"*, which is false, and a guard whose allowlist grows whenever
  it inconveniences someone stops meaning anything. **These names were never the challenger's**, so
  the move makes the guard *stronger* rather than wider.

## 193. The lower bound of the admission band is discrimination, not the clock

- **What was measured**: comparing like with like, the degenerate-versus-working gap is **0.019 µs**
  in one shape and **0.001 µs** in the other, against **0.095 µs** of run-to-run spread on a single
  unchanged arm. Over the same corpus the two produce **10 976 links and 0**.
- **Decision**: **spread** over the fixed probe set, **and decision** (at least one probe linked and
  at least one not). Both hardening-only; an optional wall-clock floor exists as a mechanism-class
  setting defaulting to zero, and the surface says it is a proxy. (v0.14.0)
- **Reason**: the plan calls the degenerate model *"the fastest available"*; measured, it is neither
  faster nor slower, so **the clock carries no signal about this failure in either direction** — a
  stronger argument for the floor than the plan's. The discrimination checks have no off switch, so
  a wall-clock floor **adds** to them. For a model whose parameters cannot be inspected — the
  cartridge — **a behavioural floor is the only form threshold-reachability can take**; see
  [F62](../findings.md) for the measured limit of its decision half.

## 195. The promotion gate measures the candidate, not whatever is in shadow

- **Decision**: the challenger arm is the scorer the candidate row describes, built by **the**
  dispatch — the same function that activates a row. (v0.14.0, F59)

## 196. The console reports what is DECIDING, not what is configured

- **What it meant for an operator**: a promoted champion, and five weights on screen that decide
  nothing, under a heading asserting that they do. It predates the tree kinds and survived two
  releases, one of them a console rewrite, because nothing had ever been promoted.
- **Decision**: split the one function into two, because it had two meanings — what the form edits,
  and what the engine is scoring with. The console leads with **"What is deciding"** and marks the
  configured weights inactive when they are. (v0.14.0, F60)
- **Reason**: the weights are still shown deliberately — an admin may retune and roll back — so the
  defect was not showing them, it was calling them active. `kind` is derived from the running scorer
  and never from the artefact row: reporting the intent of a load that failed is how a fail-safe
  becomes a second lie.

# v0.15.0 — the repository

*Ten entries, and every one of them changes a rule this project had written down as permanent. They
are here rather than in a gate document because #197 is the entry that abolishes gate documents.
From this release an entry is about six lines: decision, reason, release.*

## 197. A release writes no gate document, no scope document, no build report and no security review (v0.15.0)

- **Measured**: v0.14.0 alone produced 3 638 lines of record — 2 579 of gates across eight files,
  plus a scope document, a build report, a security review and a pre-registration. Fourteen releases
  of that is the 58 000 lines this release deletes. Without a change of convention the pile is back
  in four releases.
- **Decision**: findings go to `docs/findings.md`, five lines each; decisions go here, six lines
  each; everything else is a commit message and a `CHANGELOG` line. Working notes during a build are
  scratch files **outside** the repository.
- **Reason**: the evidence chain lives in `tests/`, not in prose about `tests/`. A guard still goes
  red when the defect is injected, and the demonstration can be re-run in thirty seconds; a document
  describing that demonstration is commentary, and commentary is what accumulated.

## 198. `docs/` is organised by what the reader is doing, not by which release produced it (v0.15.0)

- **Decision**: one file per reader task at the top of `docs/` — install, configure, operate,
  console, correlation, security, troubleshoot, architecture — plus an index, the open findings, the
  decision log, the pre-registered analysis plans, and `docs/plans/` for releases that do not exist
  yet.
- **Reason**: it is the shape Zabbix, Grafana and Prometheus use, and the reason they use it is that
  a reader knows what they are trying to do and does not know which release did it.

## 199. The historical-document taxonomy is retired, and the guard that pinned it is rewritten (v0.15.0)

- **Decision**: the live-document set becomes **all of `docs/` except the decision log**, and
  `test_the_historical_exclusion_is_exactly_the_record_taxonomy` is rewritten to assert the new,
  smaller exclusion rather than the old one.
- **Reason**: the exclusion was the guard's biggest risk when it named four directories; it is a
  much smaller risk naming one. `DECISIONS.md` stays excluded for the original reason — it is the
  record, and an entry that said what v0.6.0 believed is not a claim about what is true today.

## 200. Principle 8 is replaced: the instrument precedes the change it measures (v0.15.0)

- **Reason**: the foresight was real and is this project's best pattern — v0.7.5 fixed the feedback
  path before v0.8.0 built a dataset on it, v0.9.2 fixed the evidence boundary before v0.10.0 built
  a judge over it, v0.12.0 built a DOM harness before v0.13.0 rewrote the UI. **None of that value
  came from the specification documents; it came from the ordering.** What the documents produced
  was volume.

## 201. The decision log drops the entries no shipped code cites, and renumbers nothing (v0.15.0)

- **Measured**: 196 entries; 113 cited from `src/`, 73 from `tests/`, **129 from either**, 67 from
  neither. (The build brief predicted 118/76/138/58; the difference is reported in the release notes
  and this measurement is the one acted on.)
- **Decision**: delete the 67 no code cites; condense the 129 that survive to about six lines each —
  decision, reason, release. **Renumber nothing.** Gaps in the sequence are free.
- **Reason for not renumbering**: 129 citations in shipped `src/` and `tests/` name these numbers,
  several of them in the form *"argued in #N rather than asserted"* where the argument is what the
  docstring depends on. Renumbering means editing 129 references to fix a problem that does not
  exist.

## 202. The chain is resequenced: v0.15.0 is the repository (v0.15.0)

- **Decision**: v0.15.0 is **the repository**; v0.15.1 the package tree; v0.15.2 the console's
  defects; v0.15.3 the console designed; **v0.16.0** the external cartridge; **v0.17.0** archetypes.
  Thirteen rows.
- **Reason**: the cartridge is the project's riskiest step — a second process, a preemption harness,
  an amendment to *"ingestion is sacred"* — and taking it while a stranger cannot find the install
  instructions is the wrong order. Nothing in the cartridge's own argument (#93, #183, #184) moves.

## 203. Forward specifications move to `docs/plans/` (v0.15.0)

- **Decision**: `docs/architecture/` becomes `docs/plans/`, and `docs/architecture.md` is the
  reader-facing description of what exists.
- **Reason**: the two are different jobs and the old name was doing both. `docs/architecture.md`
  beside a `docs/architecture/` directory is a tree a reader has to guess at; "what is built" and
  "what is specified but not built" is a distinction worth putting in the path.

## 204. The pre-registration hashes' second home moves to `docs/record.md` (v0.15.0)

- **Decision**: the second home becomes `docs/record.md`. The four hashes are **copied, not
  recomputed** — from
  `docs/gates/{v0.9.0-phase-1,v0.10.0-phase-0,v0.11.0-phase-0,v0.14.0-phase-0}.md` at `3ecf237`, and
  each entry names the commit and the file it came from.
- **Reason**: the two-sided discipline is what the guard is for — one hash alone could be edited
  quietly in the same commit as the plan, two in different files make that an obviously deliberate
  diff. The discipline survives the move; only the second file changes.

## 205. The four derived fixtures become a loader (v0.15.0)

- **Measured**: the four fixture JSONs are their `eval/corpus/` namesakes with `description` removed
  and `truth` dropped from every event — 97 065 bytes nothing derives and nothing keeps in step.
  **The relation is exact in CONTENT and not in BYTES**: three re-render byte-for-byte at `indent=2`
  and `olt_storm.json` is the same 501 events serialised compactly, so a byte-level check would have
  failed on one file and a build trusting the prediction would have replaced it with the wrong
  bytes.
- **Measured, and it corrects the premise**: the derivation runs the *other* way at build time.
  `eval/corpus_gen.py` reads the four fixtures and writes the corpus, and `make corpus` reproduces
  the committed corpus byte-for-byte — so the fixtures are an input, not an output. Both copies are
  the same stream in opposite roles, **with nothing guarding them against divergence**, and they are
  replayed by different gates: the suite replays the fixture, `make eval` replays the corpus.
- **Decision**: the loader returns **parsed events**, which is what every consumer wanted anyway —
  `util.fixture_events` re-encodes them to the wire and `test_api.py` iterates them — so rendering
  never enters it. The four files are deleted, and `corpus_gen`'s four relabel functions read the
  corpus and recompute the labels over it. `eval/corpus/` is untouched: `eval/harness.py` reads
  `sorted(CORPUS_DIR.glob("*.json"))` and the frozen `c2e8a0ce…` depends on that directory's exact
  contents.
- **Reason**: a copy that drifts is worse than a derivation that cannot. Verified by execution
  against the four files **before** deleting them, with a control proving each half of the strip is
  load-bearing — stripping only `description`, or only `truth`, reproduces none of them.
- **The cost, stated**: those four relabel functions become a fixed point rather than a derivation
  from an independent source. That is a smaller loss than it sounds, because the independent source
  was a second copy of the same bytes that nothing compared; `make corpus` still rewrites the corpus
  deterministically and still fails if the labelling logic changes.

## 206. Tags are kept, completed, and gate nothing (v0.15.0)

- **Decision**: keep every existing tag, ship the three missing ones in the delivered `.git`, and
  stop treating a tag as a precondition for anything. The recovery procedure becomes three commands
  in `CONTRIBUTING.md`.
- **Reason**: a tag is a convenience for finding a release. Nothing in `make qa`, the promotion gate
  or the pre-registration guards reads one, and the one that carried real evidence —
  `v0.14.0-gate0`'s message — carries it in the annotation, which travels with the tag object.

# v0.15.1 — the package tree

## 207. Layer at the top, domains inside `engine/`

- **Decision**: the top level of the package is the **layer**; the 46-module `engine` layer is
  divided into six **domains** inside it. Rejected: layer-only, which moves the bucket into a folder
  and renames the problem; domain-only, which abandons the one structural rule this project has
  enforced since v0.7.3 and has a test for. (v0.15.1)
- **Reason**: the rule survives *and* the bucket is broken, and the guard gets stronger rather than
  weaker — `test_layers.py` stops being a 62-name dictionary somebody has to remember to edit and
  becomes an observation about where a file was saved (#212). The cost accepted is depth: a module
  path is now two components (`engine/model/attribution.py`) where it was one.
- **Measured**: 46 of 62 mapped modules were `engine` — a layer holding 74 % of the tree describes
  none of it. After the split the largest domain is nine modules.

## 208. The six domains are derived from the import graph, and the derivation is what chose them

- **Decision**: `correlate/` (9), `dataset/` (6), `model/` (9), `evaluation/` (9), `report/` (8),
  `operate/` (5). Departures from the shape the brief sketched: `scorer_contract` joins `scoring` in
  `correlate/`; `retention_policy` joins `capture` in `dataset/`; `scorer_lifecycle` is `operate/`,
  not `model/`, because it is an `EngineBase` mixin; `shadow_render` and `shadow_report` join
  `report/`, which is what the brief's own suspicion about `shadow_report` versus `agreement_report`
  was pointing at; and the brief's `shadow/` and the promotion half of its `evidence/` are one
  domain, `evaluation/`. (v0.15.1)
- **Reason**: a domain boundary that the imports cross in both directions is a boundary the code
  does not have. Grouping by name would have kept `shadow_report` away from the two report modules
  it is a sibling of, and split the judge from the promotion gate that reads its verdict.
- **Measured**: over the same 190 edges, the chosen partition has **zero** cycles between domains
  and yields a strict order — `correlate` imports no other domain, then `dataset`, `model`,
  `evaluation`, then `report` and `operate`, which nothing but the process entry points import. The
  brief's sketch has **nine** cycles across five of its six groups.

## 209. What is a layer directory, what stays at the package root, and what keeps its name

- **Decision**: three layer directories are created — `engine/`, `ingest/`, `crosscutting/` — and
  two existing packages **are** their layer and keep their names: `api/` is http, `store/` is data.
  The package root holds exactly four modules, and they are the process entry surface:
  `__init__.py`, `__main__.py`, `main.py`, `runner.py`. Rejected: `http/api/` and `data/store/`.
  (v0.15.1)
- **Reason**: `python -m netcorenoc.main` is a **public interface** — the `Dockerfile`,
  `deploy/netcorenoc.service`, `flake.nix`, `docker-compose.yml`, `README.md` and the bug-report
  template all print it — so moving `main.py` is a behaviour change, which this release makes none
  of. And `api/routes/static.py` and `store/types.py` locate `ui/` and `migrations/` as
  `Path(__file__).parent.parent / …`: moving either package changes a line that is not an import,
  and the alternative — moving the 47 UI files and 13 migrations too — is churn that buys no layer.
- **The cost, stated**: `api/` and `store/` are directories not named for their layer, so two of
  the guard's five rows stay declarations. Five, not 62 — and every row names a directory, so the
  property the release is for still holds for every module in the tree.

## 210. Two levels of nesting, and the guard says two rather than one

- **Decision**: `MODULE-ARCHITECTURE` §9's *"one level of nesting, where earned. Never two"* becomes
  **two, where earned; never three**, and `test_the_package_is_at_most_one_level_deep` is renamed and
  re-pinned to match. (v0.15.1)
- **Reason**: the second level is exactly what #207 buys, and it is bounded by the same word —
  *earned*: level one is the layer, level two is the domain, and there is no third thing a path is
  allowed to say. Leaving the guard at one and exempting the tree would make the rule a comment.
- **Note**: v0.15.1's brief states no such guard was found. It exists, at
  `tests/test_architecture.py`; the rule it enforces is what made this a decision rather than an
  oversight.

## 211. The behaviour-identity harness records 90 routes against four principals, and pins the bytes

- **Decision**: `tests/behaviour_identity.py`, driven by `tests/test_behaviour_identity.py`. It seeds
  one database per principal from `eval/corpus/fiber_cut.json` through the real ingest path at a
  fixed epoch, drives every route the app registers in registration order — reads and writes, the
  static surface included — as anonymous, viewer, editor and admin, and emits one canonical document
  whose SHA-256 is the gate figure. (v0.15.1)
- **Reason**: in a release that is entirely moves, *"the tests pass"* is weaker than *"the HTTP
  surface is unchanged"*, because the assertions were written against the code that produces the
  shape. A role is included because a principal that renders differently is a behaviour.
- **Canonicalisation is an enumerated substitution list, never a pattern**: an over-broad one
  passes the diff by deleting the evidence. Completeness is asserted by two runs in separate
  processes; the ability to fail, by a deliberate response change.

## 212. `test_layers.py` becomes a directory check, and it changes last

- **Decision**: the 62-entry `LAYER_OF` dictionary is replaced by a five-entry directory table, and
  the replacement lands **after** every module has moved, in its own commit. No compatibility shim:
  `LAYER_OF` is kept correct through every move commit and deleted in one. (v0.15.1)
- **Reason**: changing a guard in the same commit as the thing it guards is the shape that hides a
  mistake, and a shim would be a third state that nothing measures. Keeping the old dictionary
  honest through 12 move commits costs one edited line per commit and means the layer rule is
  enforced by a guard that predates the tree at every point in the release.

## 213. The import paths break, and nothing re-exports the old ones

- **Decision**: `from netcorenoc.correlate import …` becomes
  `from netcorenoc.engine.correlate.correlate import …`, with no compatibility re-export in any
  `__init__.py`. `netcorenoc`, `netcorenoc.main`, `netcorenoc.api` and `netcorenoc.store` are
  unchanged, so every documented entry point still resolves. (v0.15.1)
- **Reason**: pre-alpha, zero users, and every importer is in this repository, so the whole cost
  is one mechanical rewrite `mypy --strict` and the suite verify. A re-export would make the old
  path work forever and the tree's truth optional — the defect this release exists to remove.
  `test_structure.py::SUBMODULES` enumerates the new paths, so one that does not resolve from the
  **installed** package is a red test rather than a runtime error.

## 214. The `src/` byte-pin is recomputed in every move commit, and is renamed to stop naming v0.14.0

- **Decision**: `SRC_TREE_AT_V0_14_0` becomes `SRC_TREE_DIGEST` and is recomputed in each of the 12
  move commits rather than once at the end. The digest hashes each path alongside its contents, so a
  move already moves it. (v0.15.1)
- **Reason**: recomputing once at the end would leave the strongest whole-tree guard checking a tree
  that no longer exists for 11 commits — the `TRAP_PATH_HASHES` failure mode the brief names, at the
  scale of the whole package. The rename is because the constant would otherwise assert a claim
  about v0.14.0 that v0.15.1 has stopped making.

## 215. The citation reader is widened to f-strings, and #176 is restored (F64)

- **Decision**: `_python_citations` filters on `FSTRING_START` / `FSTRING_MIDDLE` / `FSTRING_END` as
  well as `COMMENT` and `STRING`, and decision #176 — deleted by v0.15.0 — is restored, condensed.
  (v0.15.1)
- **Reason**: PEP 701 moved f-strings out of `tokenize.STRING` in Python 3.12, so a guard written
  before that has been silently partial ever since. #201's rule is that an entry may be removed only
  when nothing cites it; something did cite #176, in an f-string, and the instrument could not see
  it. The deletion was therefore outside the rule that authorised it, and restoring the entry is the
  repair — repointing the citation would delete the argument instead.
- **Measured**: with the filter widened, the tree yields exactly **one** citation that was invisible
  before, `#176` in `tests/test_security_ui.py`, and the resolve-guard goes red on it. Controls: the
  same citation in a plain string and in a comment was seen both before and after.

## 216. The smallest agent is nine modules, and eight of them are one subtree

- **Decision**: named, not built. A `zabbix-agent`-shaped collector would be
  `ingest/{receiver,events,known_oids}.py` plus `crosscutting/{settings,logsetup,runtime}.py`, a
  transport, and — if it is to say anything about what it collected —
  `engine/correlate/{varbind_profile,varbind_accum}.py`. (v0.15.1)
- **Reason**: the release owes the agent one thing — not to make it awkward — and #207 answers it
  for free: `ingest/` imports nothing above it, so *"just the wire parser"* is a directory.
- **The finding, for whoever builds it**: `store.py` imports `events` and `known_oids`, so the
  vocabulary an agent would share is **already below the data layer** — a shared package boundary
  rather than a copied protocol, and that choice is therefore still open. The two profiler modules
  are the part that is *not* a subtree: they sit in `correlate/`, which an agent would not have.

## 217. `engine.py` moves in the first `engine/` commit, so the trap path cannot be last

- **Decision**: the move order is `crosscutting/`, `engine/operate/`, `engine/report/`,
  `engine/evaluation/`, `engine/model/`, `engine/dataset/`, `engine/correlate/`, `ingest/` — not
  the risk order the brief specifies, which puts every trap-path module last. (v0.15.1)
- **Reason**: **a package and a module of the same name cannot coexist.** The moment
  `src/netcorenoc/engine/` acquires an `__init__.py`, `import netcorenoc.engine` resolves to the
  package and `engine.py` becomes unreachable — so it moves in whichever commit creates `engine/`,
  and `operate/` is that commit. A namespace package does not help: `netcorenoc.engine` would
  resolve to the module and `netcorenoc.engine.report` to nothing.
- **What actually protects the trap path is the pin, not the ordering**: `TRAP_PATH_HASHES` moves
  with each file in the same commit, and its five values are unchanged for the whole release. The
  brief's ordering is a proxy for that discipline; where the two conflict, the discipline wins.
- **Measured**: three of the five pinned modules — `capture`, `correlate`, `learn` — still move in
  the last three commits. `engine` moves second and `receiver` last.

## 218. The module-size guard counts a module's body, not its imports

- **Decision**: `test_architecture._modules` measures lines that are **not import statements**.
  `COHESION_EXEMPT_CEILING` for `engine.py` moves 580 -> 545, and it falls because the metric
  changed rather than because the file did. Rejected: raising `MAX_MODULE_LINES`, which is changing
  a rule to fit an outcome, and `DEBT_ALLOWLIST`, which must stay empty. (v0.15.1)
- **Reason**: every moved module's import path gained two components, `ruff format` wraps what no
  longer fits in 100 characters, and `capture.py` went from 398 lines to **402** — over a guard
  about *"one noun or one decision"* — without a line of its substance changing. An import
  statement cannot hold logic, so measuring the body loses nothing and stops a package
  reorganisation from consuming a module's budget.
- **Measured**: on the moved tree, exactly one module exceeds 400 body lines and it is `engine.py`,
  which is permanently exempt. `learn.py` (393 body, 400 total) and `promotion.py` (391, 400) sit
  on the line, so this is structural rather than one awkward file.

## 219. The detail panel is removed, because no view populates it (v0.15.2)

- **Decision**: `app/context.js`, the `#context` region, its stylesheet rules and the unused import
  in `situations.js` are deleted. The shell becomes two regions. Rejected: populating it from
  Situations, which would build a second home for facts the expanded card already shows in place.
- **Reason**: the brief's reading is *"it belongs to Situations, and the shell should not render the
  region on views that do not use it."* Measured, **no** view uses it, so that reading reduces to
  not rendering it. `registry.js` states the rule this breaks — *"nothing here is a placeholder"* —
  and a permanently empty third of the screen is one. Removal was chosen over completion because
  nothing in phase 1 has a second thing to say about a selection.
- **Measured**: driven in Chromium as admin, editor and viewer over all 17 views, `#context` carries
  `context-idle` and the text *"Select something to see its detail here."* on **17 of 17** at
  1440 px, at a computed width of 320 px. Expanding a situation card does not change it.
- **Note**: the served surface goes from 90 method/path pairs to **89**, so #211's figure is a
  statement about v0.15.1's tree rather than a standing one. Removing one module is a deliberate
  diff in five places — `routes_static.STATIC_ASSETS`, `declare.UNAUTHENTICATED_PATHS`,
  `ROUTE_ORDER_BASELINE`, `UI_HASHES`/`UI_SIZES`, and the behaviour record — which is the
  deny-by-default machinery working rather than five chores.

## 220. Below 760 px the repair is the link row, not the panel (v0.15.2)

- **Decision**: the narrow-viewport rule that hid `.context` goes with the panel (#219), and the
  per-term contributions are made readable at 390 px by letting `.linkrow` wrap. No drawer, no
  second route, no inline expansion.
- **Reason**: the constraint is that the per-term contributions must be reachable on any device the
  operator has. They already were — they render in `#work`, not in the panel — so the drawer the
  brief anticipated would have solved a problem this console does not have. What is actually broken
  is narrower and cheaper: the row they sit in overflows and clips.
- **Measured**: at 390x844 the *"Why these were grouped"* section exists, is visible, is inside
  `#work`, and shows all 90 term numbers. Every one of the 30 `.linkrow` boxes overflows by 51 px
  and all 30 `.linkpair` labels fall outside the viewport with no scrollable ancestor (F67). At
  1440x900 the same measurement is 0 px and 0 labels.

## 221. There is no icon system in this release, and the glyph set is stated rather than replaced (v0.15.2)

- **Decision**: the 17 Unicode glyphs in `registry.js` stay, and no inline-SVG module is added.
- **Reason**: choosing marks that read as one family is choosing what the product looks like, which
  #223 gives to v0.15.3. Replacing 17 glyphs with 17 hand-drawn paths inside a repair release would
  spend the release's whole visual budget on the half of the problem that is not broken: a glyph
  renders, is announced correctly (each is `aria-hidden` beside a text label), and is legible.
  Inline SVG in one module remains the right answer; it is the *when* that moves.
- **Measured**: 2 `<svg>` elements in the console, both data surfaces. The glyphs are decorative in
  every one of their 17 call sites — `nav-glyph` is `aria-hidden="true"` and carries a `nav-label`
  beside it — so none of them is load-bearing for a screen reader today.

## 222. System health renders what `/api/stats` already serves, and the route does not change (v0.15.2)

- **Decision**: `queue_depth` and the five `receiver.*` counters go on the Overview. Trap rate is
  derived in the client from `receiver.received` between two polls and is labelled with the window
  it covers. `/api/stats` gains no key, so no declaration and no capability move.
- **Reason**: the appliance already measures itself and the console throws the measurements away.
  Rendering what is served is most of the value at none of the cost of a new route surface. CPU,
  memory and uptime stay absent and are recorded as absent rather than added.
- **Measured**: `/api/stats` returns 11 keys against a running appliance; the console rendered 7 of
  them and `queue_depth` plus `receiver.{received,accepted,denied,quarantined,dropped}` reached no
  screen. `receiver.denied` is the only signal an operator has that their allowlist is wrong (F68).

## 223. v0.15.3 chooses what the product looks like; this release only fixes what is broken (v0.15.2)

- **Decision**: no type scale, no spacing rhythm, no palette, no icon family, no rewritten prose.
  This release changes presentation only where the current presentation loses information or
  misstates a fact — a clipped label, a caption describing an encoding that is not there.
- **Reason**: repairing four defects and choosing an identity are different jobs and doing both
  means neither is reviewable. The rule that decides the boundary in a hard case: **ambiguity about
  whether a change is presentation or identity resolves to identity**, and it waits.
- **Measured**: `style.css` is 544 lines with **three** `@media` blocks, not the four
  `plans/v0.15.2-console.md` §2 states — one system-preference, one layout breakpoint, one
  reduced-motion. The fourth occurrence is inside a comment.

## 224. An operation test boots a real appliance, and it lives in `tests/` (v0.15.2)

- **Decision**: `tests/test_operation.py` drives a real `python -m netcorenoc.main` process — real
  SNMPv2c PDUs over a real UDP socket, arriving over time; situations asserted against the
  generator's ground truth; the console read over HTTP as a signed-in principal. It reuses
  `eval/simulation/`'s appliance host and network generator rather than reimplementing them, and
  `eval/simulation/` keeps them. Determinism is asserted on a **clock-free canonical projection**
  of the outcome, never on wall-clock output.
- **Reason**: `eval/simulation/drive_http.py` is already this test and nothing runs it; its
  ten-increment loop is half an hour of wall clock, which is why. The repair is a bounded drive in
  the suite, not a smaller reimplementation of a harness that works. `eval/` holds the frozen corpus
  and the deterministic offline harness; a live drive of the appliance is a test, so it goes where
  tests go.
- **Measured**: `eval/simulation/` is 9 modules and 2 254 lines; `tests/test_simulation.py` is 308
  lines and boots no appliance. `drive_http.py` (295 lines) and `measure.py` (278) are imported by
  nothing in the tree.

## 225. A failed startup exits; the store is closed on every path (v0.15.2)

- **Decision**: `runner.run` opens the store inside a `try:` whose cleanup always closes it, and the
  cleanup's `await asyncio.gather(*tasks)` no longer lets a failed task's exception skip the drain,
  the final maintenance pass and `store.close()`. The original exception still propagates, so the
  process still fails — it fails *and exits*.
- **Reason**: an appliance that hangs is worse than one that crashes, because every restart policy
  written for it (`Restart=on-failure`, `restart: unless-stopped`) is keyed on exit. Rejected:
  making the `aiosqlite` thread a daemon, which would be reaching into a dependency to paper over a
  cleanup path this code owns.
- **Measured**: F66 — five treatments needed `SIGKILL` after 32.0 s; two controls exited in 0.5 s
  and 12.1 s. After the repair, the same five exit on their own.

## 226. An unreadable environment variable names itself (v0.15.2)

- **Decision**: `Settings.from_env` reads each numeric variable through one helper that catches the
  conversion error and re-raises a `SettingsError` naming the variable, the value it was given and
  what it expects; `parse_allowlist` does the same for the entry it could not parse. One message
  shape, the one `legacy_env_error` already uses.
- **Reason**: the project's own rule is that a setting must never fail silently, and it built two
  careful messages to honour it. Five variables were never given one, and an operator who blanks a
  line in `.env` gets a 20-line traceback naming `''`.
- **Measured**: F69. Five variables, five bare `ValueError`s; the two documented refusals name the
  variable and its replacement.

## 227. A denied trap reaches the operator as a counter and a warning, never as a log line (v0.15.2)

- **Decision**: `receiver.denied > 0` raises an entry in `operator_warnings()` naming the count and
  the configured allowlist, evaluated where the warnings already are — per request, off the trap
  path. The receiver counters and `queue_depth` also render on the Overview (#222). No logging is
  added to `datagram_received`.
- **Reason**: principle 4. A counter incremented and reported is the right answer for anything that
  happens per trap, and the console already renders `warnings` as a banner above the work area on
  every screen — so the cheapest correct channel is the one that exists.
- **Measured**: F68 — an allowlist that refuses every source produced 0 log lines, `warnings: []`,
  and 0 rendered counters, in an arm whose control accepted all 8 traps.

## 228. d3 loads when the graph does (v0.15.2)

- **Decision**: the classic `<script src="/vendor/d3.v7.min.js">` leaves `index.html`; the two views
  that use d3 request it on mount by appending a same-origin `<script>` and awaiting it. The asset
  is still vendored, still checksummed, still licensed, still loaded from `'self'`.
- **Reason**: the standing v0.13.0 decision was *keep d3*, and that stands — writing a force layout
  is not this release's work. What was never decided is that **every** screen should pay for it.
  This is the third option the brief offers: make the cost visible by making it fall where it is
  incurred. The CSP is untouched: `script-src 'self'` permits a same-origin element, and no inline
  script is introduced.
- **Measured**: 279 706 bytes, 22x the two framework assets combined, on every cold load of all 17
  screens; `typeof globalThis.d3 === "object"` on every view in the browser drive. Two of the 17
  use it.

## 229. F65 gets a reading rule, not a guard (v0.15.2)

- **Decision**: `record.md` gains one sentence — a `netcorenoc.<module>` path in prose that does not
  resolve is a pre-v0.15.1 path, and `git log --follow` resolves it — beside the rule it already
  states for `docs/gates/…`. No guard is added.
- **Reason**: a guard that read module paths out of docstrings would have to be kept green through
  every future move, which is a standing cost paid to fix references that are already resolvable,
  and it would be a second reason to edit a docstring during a refactor. The precedent is one file
  up: the same shape, the same defence, the same answer.
- **Measured**: 50 occurrences (F70), 44 of them in `src/`. Zero are imports — `mypy --strict`
  passes over 214 files.

## 230. `flake.nix` joins the version check (v0.15.2)

- **Decision**: `tools/release_check.py` reads a fourth file, and `tests/test_structure.py` asserts
  that every place in the tree declaring a project version is one the check reads.
- **Reason**: the check exists so a release cannot be tagged with a mismatched version, and it was
  blind to a quarter of the declarations for fifteen releases. Adding the file without the test
  would leave the next declaration equally invisible; the test is the instrument, and it precedes
  the fifth file rather than following it.
- **Measured**: F73 — `flake.nix` said `0.1.0` while the check printed *"all sources agree on
  version 0.15.1"*.

## 231. What counts as broken presentation, and what waits for v0.15.3 (v0.15.2)

- **Decision**: this release changes a rendered thing only when the current rendering **loses
  information or states something false**. It fixed: a link row that clipped the pair it was about,
  a caption promising two encodings the timeline does not have, a citation on screen to a document
  deleted three releases ago, a node radius that grew past the layout's own collision radius, a
  force graph with no centring force, and a spinner with no animation. It chose nothing about type,
  spacing, colour or iconography.
- **Reason**: #223 gives the identity to v0.15.3, and the hard cases needed a rule rather than a
  feeling. *"Would an operator be misled, or unable to reach a fact?"* separates a clipped label
  from a font size, and it is the same question the rest of this project asks about a number with
  no window or a bar with no figure beside it.
- **Measured**: the graph's four nodes went from **1 of 4** on canvas to **4 of 4**, and its largest
  circle from 3.79 % of the panel to 0.34 % (F77). Nothing in the palette or the type scale moved.

## 232. `drive_http.py` and `measure.py` are removed, not completed (v0.15.2)

- **Decision**: delete `eval/simulation/drive_http.py` (295 lines) and `eval/simulation/measure.py`
  (278). The rest of `eval/simulation/` stays — `generator`, `shapes`, `labelling`, `diagnose`,
  `drive` and `appliance` are all reachable, and `appliance` is what `tests/test_operation.py`
  boots.
- **Reason**: **removal was chosen over completion, and the reason is that completing them is not
  worth it.** `drive_http.py` is the end-to-end HTTP drive this release rebuilt as
  `tests/test_operation.py`; keeping both leaves two implementations of one idea, one of which
  nobody runs and which takes half an hour when they do. `measure.py` reported the generated
  network's near-threshold pair distribution once, for a v0.14.0 gate document that v0.15.0
  deleted; nothing consumes its output and no release is going to.
- **Measured**: both are imported by **nothing** in the tree — not by `tests/`, not by `tools/`, not
  by the other seven simulation modules. `eval/simulation/` goes from 9 modules and 2 254 lines to
  7 and 1 681. `make eval` is byte-identical at `c2e8a0ce…`: neither file is on its path.

## 233. The last enabled admin is an invariant of the store, refused at the route (v0.15.3)

- **Decision**: one predicate — *"at least one enabled admin exists"* — lives in
  `crosscutting/auth.py` beside the password policy, is answered by one query
  (`store.count_enabled_admins()`), and is enforced by every route that could falsify it: role
  change and deletion today, disabling the day a disable route exists. The console also hides the
  control, and that is an affordance, never the control itself (principle 6).
- **Reason**: the alternative — a check written inline in each route — is how the two halves of F79
  came to disagree in the first place. Putting the predicate in the store and the refusal at the
  route keeps the HTTP shape (a 400 with a sentence) where HTTP concerns already live.
- **Measured**: **there is no disable route and no `set_user_disabled` in the tree** — `disabled`
  is read by `perform_login` and `get_session` and written by nothing. The brief asked for three
  injections; two are transitions that exist. Adding a disable route to make the third injectable
  would be adding a feature to test a guard, so the guard takes the transition as a parameter and
  `test_auth_invariants` asserts by execution that no route can reach `user.disabled` at all.

## 234. `bootstrap_admin` re-bootstraps when there is no admin, rather than when there are no users (v0.15.3)

- **Decision**: guard on `count_enabled_admins() == 0`, not `count_users() > 0`, and give the
  recovered account a free username (`admin`, else `recovery-admin`, else `recovery-admin-2`…) so
  it cannot collide with the demoted one. A CLI recovery command was considered and rejected.
- **Reason**: the function's own docstring said *"create the initial admin"* and its guard asked a
  different question; this is that guard corrected, not a new mechanism. A CLI command needs the
  locked-out operator to have shell access **and** to know the command exists, which is exactly what
  the person in F79 does not have — they have a browser and a restart. Security cost, stated: an
  attacker who can restart the process and read its log already owns the appliance, so minting an
  admin on a database with none lowers no barrier that was still standing.
- **Measured**: on the F79 database — two users, zero enabled admins — the shipped guard returns
  `None` and the corrected one mints a password. **The operator who is locked out today restarts
  the appliance and reads the new password from the log**; `docs/troubleshoot.md` says so.

## 235. Density is removed with its mechanism, not just its button (v0.15.3)

- **Decision**: delete the control (`shell.js`), the cookie and both accessors (`theme.js`), the
  `:root[data-density="comfortable"]` block (`style.css`), the harness's three reports of it, and
  the assertion that called it *"a first-class choice"*. One type scale, one spacing scale.
- **Reason**: removal beat completion. `comfortable` moved four tokens and **one step of the type
  ramp** (`--fs-md` 13→14), so the ratio to `--fs-lg` closed from 1.23 to 1.14 in one density and
  nothing else moved with it — two different sets of relationships, one of them chosen by nobody.
  DECISIONS #45 is why the mechanism goes too: a knob removed while its mechanism stays is worse
  than either.
- **Measured**: every reference, found by grep rather than memory — `style.css` (2), `theme.js`
  (6), `shell.js` (5), `tests/domharness/run.mjs` (3), `tests/test_security_ui.py` (1),
  `docs/console.md` (1). Nothing else in the tree reads `density()` or `data-density`.

## 236. Icons are generated inline SVG in one module, and the set is exactly what renders (v0.15.3)

- **Decision**: `ui/app/icons.js` exports one `Icon` component over a table of path data — 24x24
  viewBox, 1.5 px stroke, `currentColor`, `stroke-linecap="round"`, no fill. Seventeen view icons,
  the actions the console actually has, and nothing else. `aria-hidden` beside a text label at
  every call site, exactly as the glyphs were.
- **Reason**: `tests/test_build_step.py` rules out an icon package and `test_supply_chain.py` would
  demand a checksum and a licence for a vendored set — which is the argument for *drawing* them
  rather than acquiring them. The seventeen Unicode glyphs came from four blocks and rendered at
  whatever weight the operator's font stack chose; they were never a family (#221).
- **Measured**: `registry.js` had **zero `icon:` entries** and seventeen `glyph:` ones. A test walks
  the module and the call sites and fails on an icon nobody renders, so the set cannot grow past
  what is used (VII.3).

## 237. Three widths, and dense tables scroll with the first column frozen (v0.15.3)

- **Decision**: breakpoints at **1100 px** (below it the sidebar is a horizontal strip) and
  **720 px** (below it single-column, cards for the widest tables). Dense tables get horizontal
  scroll inside their own container with the first column sticky. Column-dropping and a card layout
  for *every* table were both rejected.
- **Reason**: a table that drops columns silently is worse than one that scrolls, because the
  operator cannot tell a missing column from an empty one; and a card layout applied to all of them
  destroys the vertical scan that is the whole reason these tables are dense. The frozen first
  column keeps the row's identity — device, or id — beside whatever the operator scrolled to.
- **Measured**: at 820 px the shipped console rendered **byte-identically to 1440 px** on every
  view of every role, because `max-width: 760px` was the only width the stylesheet reasoned about.
  Thirty-seven elements were outside the viewport at 390 px across three views (F80).

## 238. Two-factor and recovery are declarations with a release named, and no mechanism (v0.15.3)

- **Decision**: the sign-in card and the account screen carry a short, permanently visible
  statement that two-factor authentication is not available, that **v0.17.0** brings it, and that it
  will be **required for admins**. Recovery says what an operator does today: restart the appliance
  and read the new password from its log (#234). No TOTP, no secret, no email, no schema, no
  disabled control.
- **Reason**: v0.13.0 refused *"coming soon"* panels and the detail panel then spent seventeen
  screens holding a placeholder for a feature one view used (#219). A sentence that is true is not a
  placeholder; a greyed-out button promising a mechanism that does not exist is. Naming the release
  is what makes it a commitment rather than an apology.
- **Measured**: the statement is two lines on two screens and reserves **no region on the other
  fifteen**, which is the specific failure #219 recorded.

## 239. `views/` holds views; the four modules in it that are not views move to `views/parts/` (v0.15.3)

- **Decision**: move `facts.js`, `retention.js`, `model.js` and `verdict.js` into
  `ui/app/views/parts/`. **Nothing else moves.** The other fifteen modules under `ui/app/` stay one
  level deep.
- **Reason**: derived from the import graph, not from a preference for folders. `registry.js`
  imports seventeen modules from `views/` and the directory holds twenty-one; the other four are
  imported by *sibling views* (`settings.js` takes `facts` and `retention`, `scorer.js` takes
  `model`, `promotion.js` takes `verdict`) and are components, not screens. That is the one thing
  the directory currently says that is false.
- **Measured**: in-degree over the whole console. The fifteen top-level modules already separate
  cleanly by it — `dom` 27, `widgets` 23, `format` 21, `api` 19, `session` 14 are the foundation;
  `destructive` 8, `store` 6, `parameters` 4 the next tier; `shell`, `sidebar`, `login`,
  `registry`, `router`, `theme`, `vendor` are the frame at 1–3 — and **a directory per tier would
  move 15 files, rename 15 static routes and rewrite 37 import statements to encode a fact the
  graph already states.** Rejected on that measurement (VII, "do not distribute files into pretty
  folders").

## 240. The password policy is served, not restated in JavaScript (v0.15.3)

- **Decision**: `auth.password_policy()` returns `{min, max, rule}` from the same constants
  `validate_password` reads, and it travels on `/api/me` **and** on the login route's
  `must_change_password` response. The console renders nothing at all until the server has said.
  No new route.
- **Reason**: V.2 asks for an indicator that reflects the policy the server actually enforces, and
  a `12` written into `password.js` would be a second source of truth about what a valid password
  is — the day `MIN_PASSWORD` moved, the sign-in card would confidently show the old bound. It goes
  on the login response as well because the forced first change happens **before a session exists**,
  so `/api/me` is not reachable at the one moment the console needs the numbers. Adding a route for
  it was rejected: the client already makes this round trip, and VII.5 asks for a reason the
  alternative was worse rather than a third endpoint.
- **Measured**: `rule` is `"length"`, and that is the honest part — this project follows NIST
  SP 800-63B and has **no composition requirement at all**. A meter asking for a digit and a symbol
  would invent a rule the appliance does not enforce, which is the same defect as showing the wrong
  minimum with the sign reversed. The served surface is unchanged at 44 `/api` pairs; two response
  bodies changed shape and the behaviour record is where that is pinned.

## 241. `GET /api/users` says which account is the sole admin; the console never works it out (v0.15.3)

- **Decision**: each row carries `sole_admin`. The console reads it and renders a locked role and a
  reason; it does not filter the list for `role === "admin"`.
- **Reason**: the first version of the console change did filter, and
  `test_security_ui.py::test_no_module_re_derives_permissions_from_role_rank` refused it. **The
  guard was right and the code was wrong** — a console working out from a role something the
  appliance already knows is F28's shape, and the fact that this particular derivation was only
  cosmetic is exactly the argument that turns an absolute into a judgement call on every later
  diff. The predicate now exists once, on the server, beside the refusal that enforces it.
- **Measured**: one call site, one field, and the console module contains no comparison of a role
  to a literal. The guard stays an absolute with no carve-out.

## 242. `administration.py` — who may administer this appliance, in one module (v0.15.3)

- **Decision**: split `crosscutting/administration.py` out of `auth.py`: the bootstrap, the recovery
  naming, and `would_remove_last_admin`. Not re-exported from `auth` — call sites import the concern
  they are using. `auth.py` keeps scrypt, the policy, the throttle, `Principal`, sessions, tokens
  and the login flow.
- **Reason**: the size guard fired at **409 lines** against a 400 ceiling, and `DEBT_ALLOWLIST` is
  empty and stays empty (prime directive 10) — so the choice was to split or to argue for an
  exemption, and there was no invariant to cite for one. The seam is the concept this release
  created rather than an arbitrary cut: the bootstrap and the invariant are each other's
  counterweight (one makes the lost state unreachable through the product, the other makes it
  survivable when something outside the product creates it), and reading either alone leaves the
  reasoning half-stated. A re-export in the `rbac/` style was rejected because the dependency runs
  the other way — `administration` needs `auth.hash_password` — so it would be an import cycle.
- **Measured**: `auth.py` 409 → 275 body lines, `administration.py` 118. The move is 9 files' import
  lines and no behaviour: the record's only auth diffs are the two response shapes #240 and #241
  name. `BOOTSTRAP_PASSWORD_CHARS` moved with it, because its name says which module owns it.

## 243. A 1.2 type scale from a 13 px body, and a 4 px spacing grid (v0.15.3)

- **Decision**: five type steps at 11/13/16/19/23 px plus a shared 13 px body, and spacing at
  4/8/12/16/24/32. 13 px stays the body size; what changed is the relationships between the sizes,
  not the density.
- **Reason**: the previous five were each chosen for one thing and their ratios were 1.09, 1.08,
  1.23 and 1.31 — a caption one pixel from the body it labels, and a heading three ratios away from
  the text under it. Spacing had the same problem in the other direction: 4, 8, 12, **18, 28** put
  two of five steps off the 4 px grid, so components at two removes never lined up. Zabbix density
  is about how much fits on a screen, not about how arbitrary the steps are.
- **Measured**: new ratios 11/13 = 0.85, 13/16 = 1.23, 16/19 = 1.19, 19/23 = 1.21 — one scale
  rather than four accidents. `style.css` goes from 41 custom properties to 43 (the brief's figure
  of 30 was not reproducible). `--tap: 28px` is new and is the pointer floor F81 measured against:
  the theme button was 29x23 and the situation permalink 18x17. **Not** the 44 px mobile figure —
  this is a dense operations console and 44 px rows would halve what fits on a screen.

## 244. The prose that left the console is the prose that was documentation (v0.15.3)

- **Decision**: delete the paragraphs that were explaining the project to itself, keep the ones an
  operator acts on. The largest single removal is the Overview's *"Reports that are not on any
  screen"* panel — a five-row table of shell commands on the first screen an operator opens.
- **Reason**: `docs/operate.md` lines 174–179 already list all five commands, and the Makefile
  documents each at length, so this was a third copy on a dashboard; it is **deleted rather than
  relocated**, which VII.6 asks for a reason for and that is the reason. What stayed is what the
  design doc defends: an empty state that says what will fill the screen, the graph's statement
  that it is not keyboard-operable, and *"a rate with no window is a number nobody can act on"*.
  A release that deleted all of it would be worse than the current state.
- **Measured**: **2 275 → 2 004 words** of rendered English, −12 %, by the method in the commit
  message rather than an unstated one. `overview.js` 310 → 216, `promotion.js` 201 → 157,
  `facts.js` 186 → 137. The v0.15.2 figure did not reproduce because its method was never stated;
  this one is a script, and the first version of it **under-counted** — it matched `hint="…"` but
  not the `hint=${"…" + "…"}` form this codebase also uses, so rewriting a concatenated hint as a
  plain one made the count rise while the prose fell. Both baseline and result above are measured
  with the corrected version, on both trees.

## 245. "Why these were grouped" answers the storm question first (v0.15.3)

- **Decision**: a summary computed from **every** link — the weakest link and its margin over the
  threshold, the strongest, the count, and which of the three named terms is carrying the grouping
  — with the per-link decomposition behind one interaction and **complete** when opened. The
  section moves to `views/parts/why.js`; `situations.js` was 356 body lines against a 400 guard.
- **Reason**: it rendered `links.slice(0, 30)`. In a four-alarm situation that is the right screen;
  in a 400-trap storm it is thirty rows chosen by insertion order, and an operator asking *"can I
  trust this grouping?"* had to answer it from a sample nobody selected. The margin is the number
  that answers it and it was not on the screen: a grouping whose weakest pair cleared by 0.01 is
  one scorer nudge from falling apart, and one that cleared by 0.3 is not. **No verdict is
  computed** — every figure is min, max or a mean over numbers the server already sent, because a
  console that scored its own groupings would be a second scorer.
- **Measured**: the completeness assertion is red under injection at **30 of 32 links** and green
  after — but only after the fixture was grown. Driven against the corpus's own **16** links it
  passed *with the thirty-row cap deliberately reinstated*, because 16 < 30 made the slice a no-op:
  a guard that could not fail for the defect it names, found by injecting the defect rather than by
  reading the test.

## 246. The timeline's y axis had 30 px for a device name (F83, v0.15.3)

- **Decision**: `PAD_LEFT = 82` as its own constant, and the tick text clipped to what it holds;
  the full name stays in the table below, which the caption already points at.
- **Reason**: `PAD = 30` was used for all four sides, and `d3.axisLeft` draws its labels to the
  *left* of the axis. A pad alone would not have been enough either — a device label is operator
  text of any length — so the pad fits an address and the label is clipped to it.
- **Measured**: `127.0.0.2` rendered at **x = −9** at every width, six elements outside the
  viewport at 390x844 with `document.scrollWidth == clientWidth`, so nothing scrolled and the axis
  was unreadable. Zero after. **The second defect this release found on a d3 screen that no
  assertion executes**, after v0.15.2's three — the pattern is now four for four, and both times a
  browser is what saw it.

## 247. The situation detail carries the threshold its links had to clear (F84, v0.15.3)

- **Decision**: `GET /api/situations/{sid}` returns `threshold`, read from the scorer configuration
  the situation names in `scorer_config_id` — **not** from the active one — and `None` when that
  row is gone. No new route; the same additive shape as #240 and #241.
- **Reason**: the console has been passing `detail.threshold` to "Why these were grouped" since
  v0.13.0 and the route has never sent it, so the sentence *"every pair scored above the link
  threshold of X"* has always printed without the X. A score with nothing to compare it against is
  not a decomposition that can be checked, which is the whole of principle 2 — and the margin over
  the threshold is the number #245's summary is built on, so the redesign would have shipped with
  its best figure permanently absent. Reading the situation's OWN configuration rather than the
  active one matters because an admin may have retuned or rolled back since: the threshold this
  grouping cleared is a fact about when it was decided.
- **Measured**: `curl /api/situations/1` on a live appliance returned nineteen keys and no
  `threshold`; the console rendered "the threshold was not reported". Found by looking at the
  screen, not by reading the route — the old copy degraded to a grammatical sentence with the
  number missing, so nothing looked wrong.

## 248. Docker's "Enable Watch" is answered in documentation, not with four lines of compose (v0.15.3)

- **Decision**: no `develop:`/`watch:` section. `docker-compose.yml`'s header says why the button
  does nothing and what to do instead — run the process directly, because there is no build step.
- **Reason**: the finding is confirmed exactly as the brief stated it — 82 lines, no `develop:`,
  no `watch:`, so the prompt is Docker Desktop's generic offer rather than a project feature. Given
  the choice the brief offers, documentation wins on the merits and not on effort: this file is the
  **hardened production recipe** (`read_only: true`, every capability dropped, no privilege
  escalation), and `watch` is a development loop that syncs source into a running container —
  which a read-only root filesystem exists to prevent. Adding it would mean either a second compose
  file or relaxing the hardening in the one an operator deploys.
- **Measured**: the console is static ES modules served from disk and the package installs with
  `pip install -e`, so the edit loop is already *edit, reload* with **nothing to compile and no
  container to rebuild**. `watch` would add machinery to reach a state the project is already in.

## 249. v0.16.0 is the situation lifecycle; the cartridge and archetypes each slip one (v0.15.3)

- **Decision**: the release table becomes `v0.16.0 = situation-lifecycle`,
  `v0.16.1 = visualisation-search`, `v0.17.0 = external-cartridge`, `v0.18.0 = archetypes`. The two
  briefs that claimed the old numbers are re-tagged in the same commit, and the table's size guard
  moves with them.
- **Reason**: the table said v0.16.0 was the external cartridge and the maintainer's v0.15.3 brief
  states, in its own release table, that v0.16.0 is the situation lifecycle and v0.16.1 is
  visualisation and search. **The contradiction was found by the guard**, not by reading: writing
  `docs/plans/v0.16.0-situation-lifecycle.md` — which Part IX of the brief requires — made
  `test_every_release_claim_agrees_with_the_roadmap_table` go red immediately, which is the fourth
  time that guard has caught a resequencing (#202 was the third). `cartridge.md` already argues it
  should slip, so slipping it is the documented direction rather than a new opinion.
- **Measured**: thirteen rows to fifteen. The resequencing changes no code and no schedule anyone
  had committed to — the table's own §"What this document does not decide" says none of these
  releases has a date.

## 250. Two-factor is a roadmap item, and the console names the roadmap rather than a version (v0.15.3)

- **Decision**: `docs/ROADMAP.md` gains 2FA as an unsequenced item; the sign-in card and the account
  screen say it is not available and that it will be **required for admins**, without naming a
  release. This **amends #238**, which named v0.17.0.
- **Reason**: #238 argued that naming a release makes a declaration a commitment rather than an
  apology, and that is right — but the release it named was `archetypes` in the table and became
  `external-cartridge` under #249, so the console would have promised a second factor in a release
  about ONNX. A version number nothing schedules is not a commitment; it is the empty placeholder
  (#219) wearing a date. The roadmap is where this project keeps unsequenced commitments, and the
  entry there carries the constraint the release will have to satisfy.
- **Measured**: the roadmap entry names F79's shape as the design constraint — a second factor an
  admin can lose is a second way to lock the appliance out of itself, so enrolment and recovery are
  one question. The console's two declarations are unchanged in every other respect.

## 251. One recursive package-data glob, and a guard that builds the artefact (F85, v0.15.4)

- **Decision**: `package-data` becomes `ui/**/*` plus `ui/.well-known/*`, replacing six per-level
  globs. Package-data patterns are expanded by one function, `_covered_by`, which uses `glob`
  rather than `fnmatch`; both the coverage test and the guard on that test call it. A new test
  builds a wheel from a context **derived from the Dockerfile's own `COPY` lines** and stripped as
  `.dockerignore` strips it, and asserts every `STATIC_ASSETS` entry — and every UI file on disk —
  is inside.
- **Reason**: the per-level list is a rule that has to be re-obeyed every time the console grows a
  directory, and v0.15.3 grew one and did not obey it — which is the same shape as F12, the defect
  the list was introduced to fix. `**` cannot miss a level, so adding a directory stops being a
  packaging decision. The second glob stays because `**` does not match a path component beginning
  with a dot, and that was found by building a wheel and looking for `security.txt`, not by
  reading the pattern.
- **Measured**: with the per-level globs restored, the coverage guard and the artefact guard go red
  naming exactly the five files, and the artefact guard quotes the contents of a real wheel; green
  after. Reverting the matcher to `fnmatch` turns the coverage guard **and** its guard red — before
  this release the latter restated a property of the standard library and would have stayed green
  through exactly the state that shipped F85.
- **What the first draft of this decision got wrong.** It named `src/netcorenoc.egg-info/` as *the*
  masking mechanism. A 2x2 over the two files that can complete a wheel from `SOURCES.txt` shows
  **either one alone is sufficient**, and the one that matters is `MANIFEST.in`: its `graft src` is
  present in a clean clone with no editable install, so CI's wheels were complete too. The
  Dockerfile does not copy it. `MANIFEST.in` keeps `graft src` — an sdist that cannot rebuild the
  wheel is the worse defect — so the guard is what must build without it, and it now asserts the
  absence of both files rather than merely arranging it.
- `setuptools` moves into the dev extra because the artefact guard builds with `--no-isolation`, so
  it needs no network; **runtime dependencies are unchanged at five**.

## 252. The theme control is a toggle, and a card styles only its own controls (F86, F87, F88, v0.15.5)

- **Decision**: three repairs to the console, all of them where what the source said and what the
  browser did had come apart.
  1. `.login-card` styles its **direct children** (`>`), not every descendant element.
  2. The theme control returns whichever appearance the operator is not looking at, and holds its
     own state in a class component. `forceRepaint()` and its `data-theme-tick` attribute are
     deleted.
  3. `spellcheck` is passed as the boolean `false`, not the string `"false"`.
- **Reason**:
  - **F86.** `.login-card button { width: 100% }` was true of the card that existed when it was
    written. A composed `PasswordInput` later put a second button inside, and `width: 100%` on a
    `flex: none` item made it claim the row and refuse to shrink — the password field rendered
    18 px wide. A selector that acquires new subjects as the tree grows is F85's shape in CSS;
    `>` states the rule's actual meaning and keeps stating it.
  - **F87.** Three states over two appearances guarantee a dead click, whatever the ordering — so
    the ring becomes a toggle. `system` stays the default an absent cookie means and keeps its
    icon until the first click, but stops being a stop on the ring. **This is a deliberate loss:**
    the operator can no longer return to "follow the system" from the control, and doing that
    properly needs a menu, which is a design decision and not a bug fix. Separately, the control
    was rendering from a cookie the framework cannot observe, with a repaint helper that passed
    `setConnection` its own current value — a setter that returns early on an unchanged value. It
    published nothing, and the label was frozen through every click.
  - **F88.** `spellcheck` is an IDL boolean; the truthy string `"false"` set it **true**, so the
    appliance asked the browser to spell-check a password.
- **Measured** in Chromium against a real appliance, before and after: the password field 18 px →
  298 px at 1440 and 276 px at 390, the reveal button 330 px → 28 px, vertical misalignment 8 px →
  0, `spellcheck` `"true"` → `"false"`; six theme clicks with one dead one and a frozen label →
  eight clicks across both OS preferences, every one of them changing the appearance and the label
  naming the state. Focus order is unchanged — username → password field → reveal → submit — which
  is why the icon moves left by `order` and not by reordering the markup.
- **Guarded**, each demonstrated red under injection with a passing control:
  `test_no_card_styles_a_bare_element_it_does_not_own`,
  `test_every_click_of_the_theme_control_changes_what_is_on_the_screen` (which asserts on the
  per-click **trail**, because an endpoint assertion can see neither defect — the existing theme
  test read only the endpoint and saw neither), and
  `test_no_enumerated_dom_attribute_is_passed_as_the_string_false`.
- No new dependency, no migration, no server change: `src/netcorenoc/` moves only under `ui/`.

## 253. An unattributable historical `closed` becomes `resolved` / `unattributed` (v0.16.0)

- **Decision**: `0014` maps `status='open'` → `open`; `status='merged'` → `resolved` with
  `resolution='merged'`; `status='closed'` → `resolved` with **`resolution='unattributed'`**, a
  value that means *"this situation left before v0.16.0 and nothing recorded why"*.
- **Reason**: today `closed` conflates operator-closed and idle-swept, and no column distinguishes
  them. Writing `idle` would be a **guess about content** where `0008`'s one permitted data write is
  explicitly a **marker about provenance** — the same distinction that made `legacy_capture` a
  marker rather than a verdict on a label's quality. `merged` is different in kind: it is knowable
  exactly, because `merge_situations` itself wrote it.
- **Trade-off**: a sixth `resolution` value that every reader must handle, forever, for rows nobody
  will write again. Accepted, because an operator auditing two months later must be able to tell
  *"nobody looked at it"* from *"we do not know"*, and a value that says "unknown" is the only
  honest way to say so.
- **Correction to the brief**: Part IV.3 asks for *"a fifth value meaning 'before this release,
  unknown'"* while Part V.1 already registers five (`operator | self_cleared | idle | merged |
  manual_clear`). It is the **sixth**. The count is the brief's; the decision is unaffected.
- **Measured** (Phase 1, on a populated v0.15.5 database driven through the eval corpus): the
  counts of each `status` before the migration and of each `(status, resolution)` after it are
  recorded by `test_upgrade.py::test_v0155_upgrade_applies_0014_and_attributes_nothing_it_cannot`,
  which asserts the two agree row for row and that no row gained a `resolution` the old schema
  could have justified.

## 254. The correlator creates `new`; the first operator gesture makes it `open` (v0.16.0)

- **Decision**: `create_situation` writes `status='new'`. A situation becomes `open` on the **first
  operator gesture that names it** — a verdict, a close that carries one, a move, a merge, an
  operator split, a manual clear or a rename. No timer, no member count, no age.
- **Reason**: `new` means *"nobody has looked at this"* and `open` means *"an operator is working
  it"*, which is what the three tabs are for. Every alternative criterion is a threshold — five
  members, ten minutes — that nothing in this repository has measured, and a threshold chosen to
  look reasonable is the placeholder rule (#219) wearing a number.
- **Trade-off**: on a busy appliance almost every situation is `new` and the `Open` tab is small.
  That is the true statement about a NOC that has not triaged, and a tab that filled itself would
  be reporting the passage of time as operator attention.
- **Consequence, declared**: `stats.open_situations` now counts `status IN ('new','open')` — the
  live population, which is what the number has always meant. Counting `open` alone would have
  reported zero on a working appliance the moment this release shipped. Every other reader of
  `status='open'` (the idle sweep, engine-state reload, scope resolution) is widened the same way
  and for the same reason.
- **Measured** (Phase 2): the eval corpus forms 41 situations under the census's replay, and the
  count of each `status` after the replay, after one verdict, and after the idle sweep is asserted
  by `test_store.py::test_the_three_states_are_each_reachable_and_each_reached_once`.

## 255. Four routes, one per gesture, rather than one overloaded restructure route (v0.16.0)

- **Decision**: `POST /api/situations/{sid}/move`, `POST /api/situations/{sid}/merge`,
  `POST /api/situations/{sid}/split`, `POST /api/alarms/{aid}/clear`. A self-clear is not an
  operator gesture and gets no route.
- **Reason**: the alternative — one `POST …/{sid}/restructure` carrying an `operation` field —
  needs one declaration, one capability and one `ROUTE_SCOPE` entry, and that is exactly its
  defect. These four differ in **who may do them** (#256), in **what they assert**
  (`PREREGISTRATION-0.16.0.md` §2 gives each its own row), in **which objects they name** (move and
  merge name *two* situations, so the scope decision is two `situation_in_scope` calls, not one),
  and in **what they audit**. One route would give one answer to four different questions and the
  authorization table would say `situation.restructure` where four powers live.
- **Trade-off**: four route declarations, four capabilities, four audit actions and four
  behaviour-record entries instead of one. Accepted: every one of those is a line a reviewer can
  read, and the overloaded route's saving is exactly the review it avoids.
- **`/api/alarms/{aid}/clear` is not under `/api/situations`** because a zombie clear is a fact
  about an **alarm**, not about a grouping — the distinction `PREREGISTRATION-0.16.0.md` §1 turns
  into a prohibition. Putting it under a situation would put the alarm-lifecycle gesture in the
  correlation namespace, which is the misreading the plan exists to prevent, expressed as a URL.

## 256. Each restructuring gesture gets its own capability (v0.16.0)

- **Decision**: four new capabilities, all `editor`: `situation.move`, `situation.merge`,
  `situation.split`, `alarm.clear`. **30 → 34.**
- **Reason**: `feedback.write` is the power to *record an opinion*; these are the power to
  *restructure the record*. A merge mutates `situation_alarm` and changes what every later label
  refers to; an editor who may say "this grouping is wrong" is not obviously an editor who may
  rewrite it. Part VIII resolves the ambiguity to *"it does"*, and `resolve_capabilities` is
  `ceiling ∩ policy`, so four capabilities let a deployment grant labelling without restructuring —
  a configuration one capability makes unreachable.
- **Trade-off**: four rows in three tables rather than one, and an admin has more to read. Accepted
  for the reason `situation.close` was already distinct from `feedback.write` (#126's neighbour):
  the split is what makes least privilege expressible at all.
- **Measured** (Phase 3): the authorization matrix's capability and route counts before and after
  are asserted by `test_rbac.py`, whose fail-closed sweep already covers every registered route as
  each of the four principals — so the four new routes are covered by construction rather than by a
  test somebody remembered to add.

## 257. The derived name is a projection of MEMBERSHIP alone, refreshed where membership changes
     (v0.16.0)

- **Decision**: `situation.derived_name` is stored, and it is written by the same statement group
  that changes `situation_alarm` — `create_situation`, `add_alarm_to_situation`, `merge_situations`
  and the three restructuring operations, and nowhere else. Its value is a function of the member
  count and the **distinct device addresses** of the members, and of nothing else:

  ```
  0 members                         -> "(no members)"
  1 device,  1 member               -> "10.0.0.1"
  1 device,  n > 1                  -> "Storm -> 10.0.0.1"
  2 devices, 2 members              -> "10.0.0.1 <-> 10.0.0.2"
  otherwise                         -> "Storm -> 10.0.0.1 and 3 more"
  ```
- **Reason**: *"a stored name that goes stale is worse than none"*, so staleness has to be
  structurally impossible rather than promised. Deriving on read would satisfy that too, but the
  column is required (Part V.1) and a name that survives its members being pruned is the reason —
  a resolved situation keeps its name after retention has collected the alarms it was derived from,
  and at that point it can no longer be recomputed, which is `0008`'s rule 1 exactly.
- **Why not the root alarm.** `set_root` runs on **every activation** and the root moves, so a name
  that named the root would either go stale or cost a rewrite per trap. Membership is the coarser
  input and it is the one that changes rarely.
- **Why the address and never an operator label.** A device label is free text an operator typed;
  putting it inside a server-derived name would put operator-influenced text into a field the
  console renders beside an operator's *own* name, and the two would be indistinguishable. The
  address is validated at ingest.
- **Trade-off**: one aggregate query per membership change, on the batch lock. Its cost is
  **measured in Phase 2** against the two largest corpus scenarios and against the 100 000-trap
  burst guard, and reported with the release; a name that cost the ingest path more than the
  budget allows would have to become a read-time derivation instead.
- **`operator_name` is a separate column and is never written by the server.** A model does not
  propose one in this release (Part I.2), and the guard that says so is
  `test_no_model_output_reaches_operator_name`.

## 258. A card that self-cleared while held shows the change, does not apply it, and records the
     verdict against the membership the operator saw (v0.16.0)

- **Decision**: the answer Part IV.3 §6 settles, implemented by **reuse and not by a second
  mechanism**: the held card keeps its frozen payload (#173), a badge says the situation resolved
  underneath it, and any verdict it sends is recorded against `feedback_member` with
  `source='server'` taken at the instant of the gesture — F46's repair, F48's demonstration,
  unchanged.
- **Reason**: the alternative is a second reconciliation path for "the state changed while you were
  deciding", and two paths that must agree about what the operator saw are two chances to disagree.
  `record_label` already writes the server's own bag at verdict time; `situation_event` writes the
  same ordered, positional, server-authoritative shape for the gestures that have no `feedback`
  row. There is one snapshot rule in the tree and it now has two writers, not two rules.
- **Trade-off**: the operator can act on a card that is up to one poll interval behind, and the
  badge is the whole of the mitigation. That is the trade #173 already accepted; nothing here makes
  it worse, and the new gestures fail loudly rather than silently when the situation has resolved —
  a move out of a resolved situation is a 409, not a silent no-op.

## 259. `engine.py` is byte-identical; the close derives its own reason (v0.16.0)

- **Decision**: `engine/operate/engine.py` is not edited by this release. `TRAP_PATH_HASHES` and
  `TRAP_PATH_BODY_HASHES` are unchanged. Everything the state machine needs on the engine side is
  reached without touching it:
  - `store.create_situation` writes `status='new'` (the engine calls it unchanged);
  - `store.close_situation` **derives** `self_cleared` or `idle` from whether the bag still holds an
    active member, instead of taking the reason as a parameter;
  - the in-memory membership fix-ups the four operator gestures need are free functions in
    `engine/operate/membership.py` taking the engine, not a new mixin on it;
  - `new` -> `open` promotion happens in the routes, which already hold the store.
- **Reason**: the brief's Part V.6 names five modules the trap path must keep byte-identical and
  `engine.py` is not among them — but `TRAP_PATH_BODY_HASHES` names five and `engine.py` **is**, in
  place of `scoring.py`. The two lists disagree. Holding the stricter reading satisfies both, and it
  buys the strongest claim this release can make: a release that added a state machine, an append-only
  event log, five operator operations and four capabilities changed **no byte** of the file that
  carries *"ingestion is sacred"*.
- **Why deriving is not a compromise.** `_close_situation` calls the store on both paths with
  `(sid, ts)`, and what tells the two apart — whether any member is still active — is in the database
  at the instant of the call, which is the only instant at which it is still true. Passing it in
  would have made the ingest path *say* what it already *demonstrates*.
- **Trade-off accepted**: an empty bag would answer `all_cleared` True, so the derivation guards on
  the member count and an empty situation resolves as `idle`. That is Appendix B's *"an invariant
  that cannot fail"* met head-on: `SUM(status='active') = 0` is true of every empty set, and the
  guard is what stops it meaning *"the network fixed itself"* about a situation with nothing in it.
- **Honest limit**: a situation the idle sweep reaches whose members all happen to be cleared is
  recorded `self_cleared`. It is the right answer — the alarms did clear — and it is reachable only
  when a clear did not travel through `_handle_clear`.

## 260. A rename is a label, so it reuses `label.write` (v0.16.0)

- **Decision**: `POST /api/situations/{sid}/name` is a **fifth route** and does **not** add a fifth
  capability: it requires `label.write`, the capability that already governs naming a device and
  naming an alarm class. Supersedes nothing in #255 and #256; it extends the route count from four
  to five and leaves the capability count at 34.
- **Reason**: naming a device, naming an alarm class and naming a situation are one power — an
  operator who may put a word on a network element may put one on an incident. Part VIII's rule that
  ambiguity about whether a gesture needs its own capability resolves to *"it does"* is about
  distinct **powers**, and a fifth capability here would express a distinction nobody would ever
  configure. The three restructuring capabilities exist because a merge changes what every later
  label refers to; a name changes nothing but a heading.
- **Why not extend `POST /api/labels` with `kind: "situation"`.** That was the closer alternative
  and it was rejected on storage and on scope: `label` is keyed `(kind, target_id)` and the name
  belongs in `situation.operator_name`, beside `derived_name`, which is where the two-column
  distinction lives; and the scope decision for a situation is `situation_in_scope` — a membership
  test — rather than `scope.allows_ne`. One route with two storage backends and two scope rules is
  the overloaded route #255 refuses, one level down.
- **Trade-off**: an operator granted `label.write` for device names also gains the power to name
  situations, and a deployment cannot separate them. Accepted: the alternative is a capability whose
  only purpose is to be separable.

## 261. A bag's identity is its member SET; its order is the record (v0.16.1)

- **Decision**: `feedback` is keyed `(situation_id, verdict, bag_key)`, where `bag_key` is a
  SHA-256 over the situation's member ids **sorted and deduplicated** at the instant of the label.
  `member_digest` — the digest over the *ordered* bag — is unchanged and keeps its own meaning.
  Registered in `PREREGISTRATION-0.16.1.md` §2 before any code was written; migration `0015`
  implements it. Widens #68's key rather than replacing it.
- **Reason**: F89 lost the second correction of one situation, and the second correction asserts
  about a bag the first one changed. Order is what the operator *saw* and belongs to the record;
  the same alarms in a different order are the same *grouping*, so a key over the ordered digest
  would let a correlator that merely re-ordered a bag manufacture a second assertion out of one
  human decision — F36's defect in this release's clothes.
- **Trade-off accepted**: the cap on one situation's influence on learned state moves from **two
  applications** to **one per verdict per distinct membership**. Still bounded and still monotone
  in operator acts — each increment needs a membership change *and* a further POST — but no longer
  a constant. A release that finds it too loose bounds memberships; it does not drop the identity.
- **Measured**: two moves out of one situation recorded `feedback +1` then `feedback +0` before;
  `+1` then `+1` after. The control — a third post with the bag unchanged — still records `+0`.

## 262. The bag key is derived by the store, and a test is what makes that safe (v0.16.1)

- **Decision**: `store.add_feedback` computes `bag_key` itself from `situation_alarm` rather than
  taking it from the caller, so `engine/operate/engine.py` is **byte-identical** and its
  `COHESION_EXEMPT_CEILING` of 545 is untouched.
- **Reason**: the alternative was to read the bag in `apply_feedback` before the insert and pass
  the digest down, which costs two lines in the one file this project has agreed to keep readable
  in a single pass (#121, #108) and would have needed a ceiling raise. The identity of a bag is a
  fact about stored membership, which is this layer's own subject; the *observation* of a bag —
  order included — stays the engine's.
- **The compensating control, because a ratchet without one is a comment**: `feedback_member
  (source='server')` is written by the engine from `capture.server_bag`, which prefers **engine
  state** for a live situation, while the key comes from the store's own table. "They can never
  disagree" is therefore a claim, and `tests/test_bag_identity.py::test_every_labels_key_is_the_
  set_digest_of_its_own_recorded_snapshot` asserts it over the real HTTP write path on bags the
  correlator formed. If the two readings ever diverge, that test — not a production number — is
  what says so.
- **Trade-off**: one extra `SELECT` per verdict on the HTTP write path. Accepted: it is thousands
  of times rarer than the ingest path, and the alternative was inferring the schema from an
  exception on the same path (see #263).

## 263. A schema probe at `open()`, not an `OperationalError` per write (v0.16.1)

- **Decision**: `Store._has_bag_key` is answered once by `PRAGMA table_info(feedback)` after the
  migrations, exactly as `_has_lifecycle` is (#250). On a database frozen below `0015`,
  `add_feedback` issues the v0.16.0 statement byte-for-byte.
- **Reason**: `tests/test_upgrade.py` runs the **current** store against a frozen migration
  directory, which is what makes *"the migration changes behaviour and the code does not"*
  checkable at all. Without the probe that fixture does not fail — it **hangs**, because the
  `OperationalError` escapes into a started engine whose task nobody cancels, which is Appendix B's
  *"a red that was a hang"* and cost this release ten minutes of a `SIGKILL` bisect.
- **Trade-off**: one branch on the busiest write path in the API layer, and a second probe query at
  startup. Accepted for the reason #250 accepted the first: a caught exception per call infers the
  schema from a failure instead of asking once.
- **Measured**: six of twelve `test_upgrade.py` tests hung before the probe; twelve pass after it,
  and the six pinned literals moved from `latest_schema_version() == 14` to `== 15`, which is this
  release's only intended diff in that file.

## 264. The promotion path is derived from the import graph, bounded by one package (v0.16.1)

- **Decision**: `test_no_promotion_path_module_mentions_a_ground_truth_field` walks out from
  `api/routes/promotion.py` and scans every `engine/evaluation/` module the import graph reaches,
  instead of the four-name tuple it carried since v0.14.0. Four became seven (F92).
- **Reason**: a guard that lists what it checks stops checking whatever is added next. v0.14.0's
  list called itself *"the four modules the gate actually reads"* and `promotion_metrics.py` —
  which computes **all four** of the named quantities the gate reads — was not among them.
  Appendix B names this shape first, and v0.15.1 found three more instances of it.
- **Why the walk is bounded at `engine/evaluation/` rather than unbounded**: **measured** — the
  unrestricted closure from the entry point is 112 modules, four of which mention `entity_key` as
  a legitimate domain term (`store/entities.py` and three under `engine/operate/`). An unbounded
  guard could never be green, so it would be deleted or exempted, which is worse than a bounded
  one that is honest about its edge. The boundary is a named constant with that number beside it.
- **Trade-off accepted**: a promotion-path module placed **outside** `engine/evaluation/` still
  escapes this guard, exactly as it escaped the list. Its companion,
  `test_no_runtime_module_can_reach_the_simulator`, parses the whole tree and catches any *import*
  everywhere; what remains uncovered is a truth field copy-pasted into a module that imports
  nothing and lives elsewhere. Named here rather than left to be discovered a third time.

## 265. The situation card is a `views/parts/` module; the screen is the list (v0.16.1)

- **Decision**: `SituationCard`, `Detail` and `situationName` move from `views/situations.js` to
  `views/parts/card.js`. The screen keeps the list, the three tabs and the search box.
- **Reason**: the server-side search took `situations.js` to 411 lines and 20 224 bytes, over the
  400-line rule *and* over the module-graph guard's ceiling (a third of the 52 738-byte file
  v0.13.0 replaced). The honest repair to a module that is over budget is not to write less prose
  in it — it is to notice it had been two things for a while. The seam is the one the file already
  had: one half **finds** a situation, the other **judges** one. `views/parts/members.js` was cut
  out of the same file for the same reason a release earlier (#239's seam, applied again).
- **Trade-off**: one more static asset — the allowlist, the route-order baseline, the hash table,
  the size table and four lines of the behaviour record all move with it. Accepted: that ripple is
  the cost of the guard being real, and it is the same ripple `members.js` paid.
- **Measured**: 411 lines / 20 224 bytes → 213 / 10 465 and 234 / 11 473. Both halves under both
  ceilings, and no module in the console is now the old single file renamed.

## 266. The search is a parameter on the route that already lists situations (v0.16.1)

- **Decision**: `GET /api/situations?q=` rather than a `/api/search`. The match is a **query**
  filter in `store._search_clause`, over the operator's name, the derived name, the device
  address, the device label, the trap OID, the class name and the alarm instance.
- **Reason**: the answer is a list of situations, scoped and shaped by rules this handler already
  applies. A second route would have had to restate the scope predicate, the redaction, the
  `LIMIT`-after-filter rule and the shaping pass — four chances to disagree with the listing about
  what a principal may see. A client-side filter was the other alternative and cannot work: the
  device, the OID and the instance are on the **detail** payload, and what is not loaded cannot be
  searched however clever the predicate.
- **A field is matched only where the requester would be shown it**, and the gate is derived:
  `shaping.sees_raw_addresses` reads `FIELD_RULES["ip"]`, so below editor the raw address and the
  derived name are not in the predicate at all. Matching them would let a viewer confirm by typing
  what the console coarsens on the way out — the shaping axis undone through a text box, which is
  a different failure from the scope one and needs its own guard.
- **Trade-off accepted**: a viewer cannot search by address, and there is no message on screen
  saying why. Stated in the empty state's *"only the ones your account is shown"* rather than as a
  per-field explanation, because naming which fields were withheld would itself describe the
  policy to someone the policy applies to.
- **Measured**: the two refusals are demonstrated red with controls in `tests/test_search.py` —
  a scoped editor finding a hidden member's device, and a viewer finding a coarsened address —
  each beside a principal who legitimately finds the same situation.

## 267. The tab does not follow the card; the card stays while it is open (v0.16.1)

- **Decision**: a card the operator has gestured on remains in the list they are looking at until
  they collapse it, even after the gesture moves it out of that tab. The **tab does not change**,
  the badge still says `open`, and the pin lives in the screen's own state for the length of the
  visit — nowhere else, and never on the server.
- **Reason**: DECISIONS #254 makes the first gesture promote `new` → `open`, which is right and
  means the card leaves the default tab an untriaged appliance is full of. Measured in v0.16.0's
  live pass and recorded in that release's brief §5: *"the card an operator is working on
  disappears from the default tab"*. Moving the **tab** instead would be the same surprise wearing
  the other hat — the tab is what the operator chose.
- **Trade-off accepted**: for as long as the card is open, the list shows one row the tab's own
  predicate excludes. It is visibly `open`, it is the row the operator is reading, and collapsing
  releases both the pin and the held payload together — so the two notions of "I am working on
  this" have one lifetime rather than two.
- **Why not "let the card linger for N seconds"**: a timer is a second, invisible piece of state
  whose expiry an operator cannot predict, and the card would then vanish mid-sentence. Collapse
  is a thing they do.
- **Amended by its own live pass, before it shipped**: choosing a tab releases every pin too. The
  first implementation kept them, and Chromium showed a card pinned in "New" still on screen after
  a switch to "Open" — present in both lists at once. Picking a tab is the operator asking for a
  different list, which is not the act the pin is a courtesy about. A courtesy that outlives its
  reason is the second, private notion of state this entry refused to build.

## 268. The timeline gains two filters and no gesture (v0.16.1)

- **Decision**: `GET /api/timeline` takes `ne_id`, `since` and `until`, all applied in SQL. The
  screen gains **no gesture at all**, and that is the registered answer rather than an omission.
- **Reason (the gesture)**: `PREREGISTRATION-0.16.0.md` §1 extends the `incumbent_linked`
  prohibition to *any signal that is not an assertion about a grouping*, naming the alarm lifecycle
  explicitly. A raise and a clear are facts about an **alarm**. A "this is wrong" control on a
  timeline mark would be exactly the prohibited signal in a new shape, and Part VII rule 5's
  *"none, and here is why"* is the honest answer.
- **Reason (the key)**: the element filter names an element by `ne_id` — the same key the scope
  predicate uses — and **not** by the rendered `device` string the marks carry. Two elements can
  share a label, so filtering on the display string would be v0.7.0's defect asked for on purpose
  (F35, DECISIONS #67). That is why a mark now carries `ne_id`: the console cannot filter by a key
  it is not given, and an NE id discloses nothing new — `/api/entities` has served it to viewers
  since v0.5.0.
- **Trade-off**: the timeline response shape changes for the first time since v0.7.1, and
  `tests/test_upgrade.py`'s "three documented changes" became four. The count left that test's
  name in the same commit, which is F92's lesson applied to a test name.
- **Measured**: with a busy neighbour and `limit=1`, a query filter returns the asked-for element's
  marks and a render filter returns **nothing** — which reads on screen as *"this element is
  quiet"*. `tests/test_timeline.py` pins both directions.

## 269. `by user:2` becomes `by alice`, and `FIELD_RULES` decides who is told (v0.16.1)

- **Decision**: `situation_events` returns `actor_name` beside `actor` — the username if that
  account still exists, `NULL` if it does not or if the actor was a service token. `actor` is
  unchanged and remains the record. The name carries a `FIELD_RULES` entry at `editor`, so a viewer
  receives the reference.
- **Reason**: the reference is correct, unforgeable and useless to a human reading their own work
  (v0.16.1 brief §5). Resolving it raises two questions and both are answered rather than avoided:
  a **deleted account** falls back to the reference and never to an invented name — `0011`'s rule
  that unknown is not a value you may fill in, applied to a person — and **who may read it** is
  decided by the one module that owns field-level authorization, not by a condition in a query.
- **Why `editor` and not `admin`**: an editor is who makes gestures and reads their own history,
  which is the entire reason the name exists. `admin` would have resolved the question by deleting
  it.
- **Why dropped rather than coarsened**: half a username is not a weaker fact, it is a puzzle. The
  reference is already beside it and is a complete answer to *who*.
- **Trade-off accepted**: an editor learns the usernames of other operators who have acted on
  situations they can see. That is narrower than the roster (`GET /api/users` stays admin-only) and
  is the minimum an incident history has to disclose to be an incident history.

## 270. The graph's analytics were already on the wire (v0.16.1)

- **Decision**: "which elements alarm most" and "which relationships are strongest" are rendered
  from `active_alarms`, `weight` and `n` — three numbers `/api/graph` has served since v0.13.0 —
  computed in the client. **No route was added, and no charting library** (Part VII rules 1 and 2).
- **Reason**: v0.15.2 found `/api/stats` serving eleven keys while the console rendered five, and
  this is the same finding on a different route: the drawing encoded `active_alarms` as a radius
  that **saturates at 24 px** (F77) and `weight` as an opacity, so the screen answered both
  questions in quantities that cannot be read off. The numbers were being thrown away.
- **`n` is shown beside `weight` and that is not decoration**: a pair seen six times can already
  reach an affinity of 0.83 (F61, measured), so a table printing the score alone would present a
  claim from six observations and one from hundreds as the same fact.
- **The graph gains no new gesture kind.** An assertion that two *elements* are unrelated is not in
  `PREREGISTRATION-0.16.0.md` §2's registered map, and inventing one to satisfy decision 1 is what
  Part VII rule 5 forbids. What it gains is that its **existing** gesture — renaming a device,
  `label.write`, double-click only since v0.13.0 — is now a button in a table, so it is reachable
  from a keyboard for the first time on a screen whose own caption said it was not.
- **Measured**: the tables are ordinary DOM, so the harness executes them —
  `tests/test_ui_invariants.py` now asserts both, with a control on an empty graph. The drawing
  itself is still not covered and the file still says so.

## 271. Entities and alarm classes both survive, and one of them was missing its verb (v0.16.1)

- **Decision**: neither screen is deleted or merged (decision 4). `views/classes.js` gains the
  control its own caption has promised since v0.13.0; `views/entities.js` is unchanged.
- **Reason — entities**: the brief's §12 calls it a duplicate of the graph. It is the graph's
  **only** keyboard-operable form — the drawing says so itself — and it carries the varbind
  profiler, which is the product's explainability claim one level below correlation and appears
  nowhere else. Deleting it would delete the only accessible path to the network view.
- **Reason — alarm classes**: *"a list with no statistics"* was the charge, and the answer is not
  statistics. The screen said *"a label you set here is cosmetic"* and **there was no control to
  set one**: `POST /api/labels {kind: "class"}` was reachable from no screen in this console. A
  screen that describes an action it does not offer is worse than one that offers nothing.
- **No statistics were added**, and that is Part VII rule 4 rather than an oversight: nothing
  serves a per-class alarm count, and the choice was between inventing a route for a number nobody
  named a question for and leaving it. Recorded as an open question rather than built.
- **No new capability**: naming a class is `label.write`, the same power that renames a device and
  names a situation (DECISIONS #260), and the screen gates its own control with `can()`.

# v0.16.2 — the critical repairs

## 272. The release chain lives in the table, and five rows join it without one moving (v0.16.2)

- **Decision**: `docs/plans/releases.md` gains rows for v0.16.2 through v0.16.6 and no existing row
  moves. The five are described there in one line each plus a dependency argument; none gets a
  brief, and the detail of an unbuilt release stays out of this document exactly as that document's
  own §"What this document does not decide" requires.
- **Reason**: the maintainer planned five releases and they existed only in a prompt. A chain whose
  next five links live outside the repository is a chain `tests/test_documentation.py` cannot check,
  and the guard it enforces — one answer to *"what is release X"* — is worth nothing over releases
  the table does not name.
- **Why an extension rather than a resequence**: the four previous edits to that table each moved a
  release already in it (#170, #184, #202, #249). This one adds releases that were never in it, so
  no claim key changes and no shipped row is touched. `test_the_release_table_parses` records the
  difference in the same comment that records the four permutations.
- **Trade-off accepted**: the table is now twenty rows and reads as a schedule rather than a chain.
  The alternative — five brief documents for five unbuilt releases — is the pile #197 deleted 57 000
  lines to prevent, and a brief for a release nobody has started is a draft that goes stale before it
  is read.

## 273. Six of the seven promotions survive; the move's DESTINATION is the one that goes (v0.16.2)

- **Decision** (`PREREGISTRATION-0.16.2.md` §2.2, decision 1): `store.promote_situation` keeps six of
  its seven call sites — the verdict, the move's **subject**, the merge's subject, the split's
  subject, the rename and the manual clear — and loses `routes/lifecycle.py`'s second call, which
  promoted the situation an alarm was moved **into**.
- **Reason**: `open` means *"an operator is working it"* (#254). The other six name a situation the
  operator was **looking at**; the destination of a move is an **id they typed**. `lifecycle.js`
  offers no picker deliberately — the id is what an operator pastes from a chat during an incident —
  so the destination is the one situation in the estate that a gesture promotes without anybody
  having read it.
- **The harm is concrete, not theoretical**: promotion moves a card out of the **New** tab, which is
  where the operator who has *not* looked at it would find it. The gesture was therefore hiding a
  situation from the queue that exists to surface it — a smaller relative of the defect this release
  is named for.
- **Why the merge is not symmetrical**: `operator_merge` **resolves** the peer (`resolution='merged'`),
  so a merge has no live second situation to promote and no second call site to decide about.
- **Not changed**: the new situation an `operator_split` creates stays `new`. Adding a promotion
  there would be adding an implicit one in the release that removes one, and §2.2 is explicit that a
  restructuring gesture says the *previous* grouping was wrong and not that the result is right.
- **Measured, before the change**: `tools/corpus_census.py --gestures` reports `asserting_bags 10`,
  `asserting_incidents 10`, `asserted_negative_pairs 2 222` (1 050 from one bag) — the plan's §0
  figures, reproduced on this tree. A bare promotion writes no label, so removing one is predicted
  to move none of them: `PREREGISTRATION-0.16.2.md` §4.1, the expected branch, and §4.3 says what to
  do if the number rises instead.

## 274. The idle-but-active situation is DERIVED, and a stored flag would be a cached clock (v0.16.2)

- **Decision** (decision 2): a situation that is live, untouched since the cutoff and still holding an
  active alarm stays `status='open'`/`'new'` and is **derived** at read time. No fourth status, no
  column, **no migration `0016`**.
- **Reason**: staleness is a function of `now`. A stored flag is a cache of a clock reading and is
  wrong between every pair of sweeps — it would say `stale=0` for the 3 599 seconds after a pass and
  be a lie for most of them. Deriving it makes the answer correct at the instant it is asked, which
  is the only instant it is asked.
- **Why not a fourth status**: Part VII's rule, and the arithmetic behind it — `LIVE` is read by the
  sweep, the engine's state reload, the scope resolution, the `open_situations` stat and three
  console tabs. A fourth value is six readers' worth of work to express a fact that `updated_at` and
  `situation_alarm.status` already carry between them.
- **Reachability, which is the risk this decision takes on**: a derived state nothing computes does
  not exist. `store.idle_active_situations` is the one expression, it is served through
  `/api/stats`, and `test_lifecycle.py::test_the_sweep_partitions_the_idle_population` asserts the
  two halves are disjoint and that **both are non-empty** on the same fixture — a partition with an
  empty arm is the failure this guard is written against.
- **Trade-off accepted**: two `SELECT id` statements per maintenance pass where there was one, over
  the population the sweep already scanned and under the lock it already holds. The pass runs every
  five seconds and off the ingest path, so the cost is paid where this project has always been
  willing to pay it.

## 275. The sweep raises the warning it already has a channel for, and writes no audit row (v0.16.2)

- **Decision** (decision 3): after each maintenance pass, `MaintenanceMixin` counts the live
  situations that are idle **and** still hold an active alarm and exposes them through
  `engine.stale_situation_warnings()`, which `runner.py` composes into the operator-warning list
  beside the seven that are already there. No audit row, and no new mechanism.
- **Reason**: *"nobody has touched this in an hour and an alarm is still on"* is the most actionable
  sentence this appliance can produce, and the channel that carries *"the trap allowlist is empty"*
  and *"shadow training failed"* to `/api/stats` is exactly the right one. Building a second
  mechanism for the most important message would be the argument against the first one.
- **Why not an audit row**: the pass runs every five seconds for the life of the appliance. A row per
  pass is 17 280 rows a day recording that nothing changed, and the audit chain is a record of
  **actions**, not of observations — `entity.promote` and `severity.confirm` are written when the
  appliance *decides* something, which is the discriminator.
- **Why not in `engine.py`**: prime directive 4 — the trap path's hashes are unchanged, so the count
  is taken in `maintenance_loop`, which left `engine.py` in v0.9.0 (#121) and is the point that
  already runs after the pass has released the lock. `_idle_active_count` is a class-level default on
  `EngineBase` for the reason `scorer_model_version_id` is (#254's neighbour): `Engine.__init__` is
  in the file that may not change.
- **Measured**: the warning is derived from the same expression the sweep partitions on, so the
  number in the warning and the situations the console badges cannot disagree.

## 276. `warning` is LOW, `indeterminate` is UNKNOWN, and MEDIUM is not invented (v0.16.2)

- **Decision** (decision 4): five vocabulary ranks map to **five** rendered bands, not four.
  `critical`→CRITICAL, `major`→MAJOR, `minor`→MINOR, `warning` (rank 3)→LOW, and **rank 4**
  (`indeterminate`, `cleared`)→UNKNOWN. An alarm with no learned severity is UNKNOWN too, and the two
  are distinguished by their text, which is the element's own word or the absence of one.
- **Reason — the collapse that was wrong.** `format.js` folded ranks 3 and 4 into LOW, so an element
  that reported `indeterminate` — the vocabulary's own word for *"I do not know how serious this
  is"* — was rendered as *"low"*. That is a claim about seriousness the element never made, and it
  is the same defect the module's own docstring already names for the blank cell: *"a blank would
  read as 'no severity' rather than 'not learned yet'."* Applied consistently, it condemns the
  collapse.
- **MEDIUM is not introduced.** The maintainer's scale names one and `SEVERITY_VOCAB` has no token
  that maps to it. The two ways to produce one are to rename `minor` — inventing a word no NE emits
  and no MIB carries — or to add a band nothing can reach. A badge that can display a level the
  appliance cannot produce is worse than one that displays four.
- **What an operator sees**, stated because the question was asked that way: `warning` renders as a
  **LOW** band carrying the word *warning*; `indeterminate` renders as an **UNKNOWN** band carrying
  the word *indeterminate*, visibly the same band as a never-learned severity and visibly a different
  cell from it.
- **Measured**: on the whole labelled corpus, 0 of 2 252 alarms resolve a severity at all
  (`tools/evidence/severity_census.py`), so every band above is reachable today only through the
  console's own fixtures. That is the measurement, not an excuse: it is why v0.16.3 exists.
- **Honest limit, recorded rather than fixed**: for a `kind='int'` severity candidate the rank is the
  raw integer, so ranks above 4 exist and fall into LOW with no upper bound. Nothing in the corpus
  produces one; F99.

## 277. Filled pills, ordered by luminosity, and the glyphs stop repeating (v0.16.2)

- **Decision** (decision 5): `SeverityCell` renders a filled, rounded badge. Five bands, each with
  its own fill, its own ink, its own **distinct** glyph and its text — the rule `format.js` has
  documented since v0.13.0, now true of the glyph as well.
- **Reason the glyphs changed**: `critical` and `major` both rendered `▲`. Two adjacent bands that
  share a glyph AND sit two hue-steps apart on the red-orange axis are one encoding, not three, and
  they are the exact pair that collides under deuteranopia. They are now `▲` and `◆`, with `●` for
  minor, `▬` for low and `?` for unknown — five shapes no two of which are confusable at 11 px.
- **The luminosity ladder, which is the accessibility rule made mechanical**: the fills descend in
  weight from a deep saturated red at CRITICAL to a light neutral at UNKNOWN, so the ordering
  survives when hue does not. Colour, glyph and text are three encodings and any one of them alone
  carries the rank.
- **Why the fill is a token pair and not a filter over the existing colour**: the existing `--alarm`,
  `--major`, `--minor`, `--low` and `--unknown` are **text** colours chosen to be legible ON the
  background. Reusing one as a fill would put ink on a colour that was never picked to hold it, and
  the two themes would fail in opposite directions.
- **Trade-off accepted**: ten new custom properties per theme block, which is the one exception Part
  VII rule 3 allows. No icon set, no design tokens beyond the severity colours.

## 278. `api/routes/`, derived from the import graph, and the guard that would have gone quiet (v0.16.2)

- **Decision** (decision 6): the twelve `routes_*.py` modules move to `api/routes/` and drop the
  prefix — `api/routes/read.py`, `api/routes/lifecycle.py`. The seven that remain at `api/` are the
  machinery every route consumes: `app`, `context`, `declare`, `models`, `perimeter`,
  `governance_cache`, `__init__`. The HTTP surface is unchanged and the behaviour record is the gate.
- **Reason, derived rather than chosen**: v0.15.1's method is to read the import graph, and it gives
  exactly **one** boundary here. Every route module imports `context`, `declare` and `models`; the
  machinery imports no route module except `app.py`, which assembles them; and **no route module
  imports another** — measured, twelve of twelve. A functional five-way split (read / operate /
  model / administer / public) would be a grouping the code does not exhibit, and five directories
  averaging 2.4 files is worse navigation than one list of twelve.
- **What the move found, which is the reason it earned its place**: `tests/apisource.py` — the corpus
  four text-scanning guards read (F28, F34, F39, and the scorer caveat) — globs `PKG_DIR.glob("*.py")`,
  **non-recursively**, and asserts the concatenation exceeds `MIN_SOURCE_CHARS = 60 000`. The seven
  machinery modules alone are 74 640 characters, so a move into a subdirectory would have dropped
  every route module from the corpus and left all four guards passing over source that contains no
  routes. Both halves are repaired in the move's own commit: the walk is recursive, and the floor is
  raised to a figure a subset cannot clear. F98.
- **Trade-off accepted**: twelve renames and every path-pinning reference updated in the same commit.
  Nothing else changes; `MODULE_ORDER` keeps registration order, which is what makes the scanning
  guards' slices mean what they meant.

## 279. A Hypothesis profile, because the coverage figure was a property of the search (v0.16.2)

- **Decision**: `tests/conftest.py` registers and loads one profile — `derandomize=True`,
  `database=None` — and nothing else about the suite changes.
- **Reason**: no profile was registered anywhere in this project, so Hypothesis ran with a random
  seed and a persistent example database. A property test explored different inputs on different
  runs and replayed a shrunk failure on any machine that had one cached, so different branches
  executed and the coverage percentage moved. **The instability was in the search, not in the
  suite** — which is why the v0.16.1 handoff (95.90 / 95.94 / 95.96 on one tree) and the reviewer
  who got 95.88 three times running were both reporting honestly.
- **Trade-off accepted**: a derandomised search stops accumulating coverage of the *input* space
  across runs, which is a real loss. It is taken because a property that fails only on one
  machine's cached example is one nobody can act on, and because a release cannot compare its
  coverage to the last one's if the number is a function of what the last run happened to draw.
- **Measured**: 169 property-driven tests across four modules pass under the profile, and the
  release's two coverage runs are reported in the handoff against exactly this configuration.
- **Not decided here**: whether `max_examples` should move. The one test that sets it
  (`test_governance.py`, 250) keeps its own setting, because a profile that silently overrode a
  deliberate per-test budget would be the placeholder rule (#219) in a new register.

# v0.16.3 — the operator's declaration

## 280. The class name has one home, and the loser is settled by `0008`'s own rule (v0.16.3)

- **Decision** (decision 1): `alarm_class.name` and `alarm_class.vendor` are **dropped**. The
  declared class name lives in `label`; the derived one is computed at read time from
  `known_oids.trap_name(oid)`, and the vendor from `known_oids.vendor_of(oid)`.
- **Reason**: the brief asks which of two homes readers use, and the count is a tie — both are read
  by exactly `list_classes`, `situation_detail` and `format.js::alarmName`. The tie breaks on
  `0008`'s registered storage rule instead: *store what cannot be recomputed, derive what can*. Both
  columns are **pure functions of `oid`, which is in the same row**, so both are stored derivations
  and have been since `0001`. What an operator types cannot be recomputed; that is the difference,
  and it is the only one that matters.
- **Measured**: on a ten-scenario replay, stored `name == trap_name(oid)` for **48/48** classes and
  stored `vendor == vendor_of(oid)` for **48/48**. Dropping them changes no served value today, and
  stops the stored copy going stale the day `IANA_ENTERPRISES` gains an entry.
- **Trade-off accepted**: two reads that composed the precedence in SQL (`timeline_marks`,
  `list_state_clears`) now compose it in Python through one function, `types.class_display`. Two
  `COALESCE(cl.label, c.name, c.oid)` copies become one implementation, which is the point.
- **Not decided here**: `alarm_class` keeps `first_seen`/`last_seen`; they record observation, not
  derivation.

## 281. `kind='ne'`, because `device.id == ne.id` is a coincidence and not a contract (v0.16.3)

- **Decision** (decision 2): `label.kind` gains **`ne`** and loses **`device`**. `0016` migrates
  every `device` row **by address** — `label ⋈ device.id ⋈ ne.ip` — never by id. Every reader joins
  `kind='ne'`, and `POST /api/labels {kind:"device"}` is refused (422) rather than aliased.
- **Reason**: Entities reads `ne` and the console wrote `label(kind='device', target_id=device.id)`,
  so a name written from the graph was invisible on Entities forever. A join fix would work **only
  while the two ids coincide**, and nothing makes them: no foreign key, no shared key, two
  independent `AUTOINCREMENT` sequences, and one migration (`0003`) that preserved ids on a
  backfill. That is F53's shape — a property that holds by accident — and the release that relies
  on it is not the one that breaks.
- **Measured**: `device.id == ne.id` for **25/25** addresses on a populated corpus database, and
  `sqlite_sequence` shows `device` and `ne` both at 25. The coincidence is real; the contract is
  absent. Migrating by address is correct either way.
- **Trade-off accepted**: one breaking request-shape change on a pre-alpha appliance with one
  client, declared in the behaviour-change list. The alternative — accepting `device` as an alias
  for `ne` — keeps two names for one concept, which is the thing being removed.
- **What it also repairs**: `POST /api/labels` already asked `scope.allows_ne(body.id)` about a
  **device** id. Under `kind='ne'` that call is correct by construction rather than by coincidence.

## 282. A vendor is not a name, so it does not enter the name chain (v0.16.3)

- **Decision** (decision 3): `format.js::alarmName` is unchanged — `class_label || class_name ||
  class_oid`. A new `classVendor(alarm)` returns the vendor **only when the name chain fell through
  to the raw OID**, and the class cell renders it as a subordinate, muted qualifier beside the OID.
- **Reason**: appending the vendor inside `alarmName` would make `Huawei` occupy a slot the whole
  chain reserves for a *name*, and an operator reading a name column would be told a manufacturer
  when the appliance still does not know what the trap means. Rendering it beside the OID says
  exactly what is true: *this is an unnamed Huawei trap, here is its OID*.
- **Measured**: 48 classes, **2 named, 46 vendored, 0 declared**. So the qualifier reaches 46 of the
  46 rows that would otherwise be a bare OID, and the *name* is still absent for 46 until an
  operator declares one. Both halves are reported; the first alone would be the triumphant number
  Appendix B warns about.
- **Trade-off accepted**: the class cell holds two strings where it held one. It is two strings on
  the rows that had the least information, and one on the rows that had a name.

## 283. Severity is declared per class, with the key already wide enough for the refinement (v0.16.3)

- **Decision** (decision 4): `label` gains `qualifier TEXT NOT NULL DEFAULT ''` and its primary key
  becomes `(kind, target_id, qualifier)`. A severity declaration is
  `kind='severity', target_id=<class id>, qualifier='', label=<vocabulary token>`.
- **How class + varbind arrives without a second migration**: the later release writes
  `qualifier=<varbind OID>` into the column and the key that already admit it, and the read becomes
  *longest matching qualifier wins* — code, not schema. Nothing is repurposed: `''` means
  *"the whole class"* today and still means it then.
- **Reason the value is a vocabulary token and not a rank**: `known_oids.severity_rank(token)` is a
  pure function, so `0008` says derive it. It also means a declared severity can never land outside
  the five rendered bands, which is the half of F99 a declaration is allowed to solve.
- **Trade-off accepted**: SQLite cannot widen a primary key in place, so `0016` rebuilds `label`
  (create, copy, drop, rename). It is additive in effect — every existing row survives with
  `qualifier=''` — and it is the one table in the schema small enough for that to be free.

## 284. The declared wins, both are kept, and it can be taken back (v0.16.3)

- **Decision** (decision 5): precedence is a **read-time** decision. The learned severity is written
  and read exactly as before; a declaration is a separate row that the read prefers. Every response
  carrying a declared severity also carries the learned one, so the pill can mark which is in use
  and name the other in its `title`. A declaration is withdrawn with
  `DELETE /api/labels/{kind}/{target_id}` (`label.write`, the POST's scope rule).
- **Reason for a route rather than an empty-string POST**: `LabelIn.label` is `min_length=1`, and
  relaxing it so `""` means *delete* would make a mistyped save destroy a declaration silently. A
  declaration that cannot be undone is one nobody makes; a declaration undone by accident is worse.
- **Reason the learned value is never overwritten**: an operator and 200 observations disagreeing is
  the cheapest evidence this project can buy, and an overwrite spends it. Directive 4.
- **Trade-off accepted**: one new route and one more row in the authorization matrix, against a
  gesture the operator can reverse without an admin.

## 285. The disagreement prompt interrupts on two steps, and a cancel does not write (v0.16.3)

- **Decision** (decision 6): the confirmation appears **only** when the row's learned
  `severity_rank` is non-null, **is itself inside the 0–4 vocabulary scale**, and differs from the
  declared rank by **≥ 2**. Confirm writes the declaration; **cancel does not write it**.
- **Correcting the brief**: §IV.2 reads the decline as *"kept, with the disagreement recorded"*. A
  cancel that writes anyway is not a confirmation — it is a notification wearing a dialog's
  clothes, and the second one an operator meets is dismissed unread. The prompt is rare by
  construction precisely so that it can afford to mean something.
- **Where the disagreement is recorded**: server-side and without trusting the client. A
  `kind='severity'` write records `declared_rank` and the distinct learned ranks of that class's
  alarms in its `label.set` audit row. No training row — decision 286.
- **Why an out-of-scale learned rank does not prompt**: F99's integer scale (ranks 10, 20, 30) is
  not the declaration's scale, so the appliance holds no *comparable* opinion and has nothing to
  interrupt with. The guard is `|declared − learned| ≥ 2` **on 0–4**, not on whatever integers a
  vendor chose.
- **Measured**: on the corpus, **0 of 2 252** alarms resolve a severity at all, so the prompt is
  unreachable there. It is rare by construction and the measurement says so rather than the design.

## 286. A declaration asserts nothing about a grouping (v0.16.3)

- **Decision** (decision 7): no declaration — name or severity — produces a training row, and
  `PREREGISTRATION-0.16.0.md` §2's gesture-to-assertion map is **unamended**.
- **Reason**: a name is not a claim about which alarms belong together, and a severity is a claim
  about a *kind of trap* rather than about a *link*. Part VIII's rule resolves the ambiguity the
  same way, and the conservative reading costs nothing that a later release cannot add.
- **Trade-off accepted**: the appliance learns nothing from an operator's severity, which is a real
  loss and the right one — the alternative is inventing an assertion the preregistration never
  declared, which is the failure mode that document exists to prevent.

## 287. Declared text is shaped, because a name an operator chose can carry an address (v0.16.3)

- **Decision** (decision 8, F104): `device_label`, `class_label`, `ne_label` and `operator_name`
  join `_COMPOSITE` and take `("editor", _COARSEN)`. Each address token inside the string is
  coarsened by `coarsen_situation_name`, exactly as `derived_name` has been since v0.16.1.
- **Reason**: `FIELD_RULES` reasons that *"a label is free text a person typed, and a label passes
  through"*. That is true of the string's **origin** and false of its **content**: an editor may
  type an address a viewer's own response coarsens two fields away. It is commit `8609962`'s defect
  in the declared register, and this release puts declared text on four screens.
- **Measured**: with a device declared `core-sw at 127.0.0.10`, a **viewer** receives
  `device_ip: "127.0.0.0/24"` and `device_label: "core-sw at 127.0.0.10"` in the same body, on
  `GET /api/situations/{sid}` and `GET /api/graph`. Control: with the declaration removed, the raw
  address appears in neither. `operator_name` leaks identically on the list and the detail.
- **Why coarsened rather than dropped**: dropping loses the operator's name for every viewer to
  hide an address most names do not contain. Coarsening removes exactly what shaping hides and
  keeps what it does not, and it reuses the coarsener that already exists.
- **Trade-off accepted**: a viewer may see `core-sw at 127.0.0.0/24`, which is a name nobody typed.
  That is the same trade `derived_name` already makes, and it is the honest one.

# v0.16.4 — the console's shell

## 288. The bell holds the warnings the banner already carries, and its link is derived (v0.16.4)

- **Decision** (decision 1): the navbar gains a bell holding **every** entry of `stats.warnings`
  plus each open ingest gap. The banner above the work area keeps the ingest gap and loses the
  warning strip — one home, not two. A warning links to Settings when its text names a parameter
  the console already knows about; one that names none renders as text with **no link and no
  affordance**.
- **How the link is derived rather than listed**: `parameters.js` already holds `SETTINGS` and
  `RESTART_REQUIRED` — label, key and environment variable — because the Settings screen renders
  them. `warningTarget` asks whether a warning's text contains a parameter's label or its
  environment variable. Add a parameter and its warnings link themselves; delete one and the link
  disappears. A pair table written here would be Appendix B's guard that lists what it checks.
- **Why no link rather than a link to something**: an ingest gap, a crashed background task and a
  stale situation have no setting that resolves them. A control that navigates somewhere unhelpful
  teaches an operator that the bell's links are noise, which costs the three that work.
- **Measured, and it corrects this entry's own first draft.** Predicted two of nine; driven
  against `warningTarget` in a browser with one representative string from every producer
  `runner.py` composes, it is **3 of 10**: the empty allowlist and the missing TLS certificate,
  plus the denied-trap warning, whose repaired F107 wording names the allowlist by label where the
  old one named it by value. The other seven — a crashed background task, the entity cap, a
  storage error, a stale situation, shadow training, degraded capture, a broken audit chain —
  resolve to nothing and render as text. Reported as a fraction rather than as *"linking works"*;
  the seven are the reason the no-link case had to be designed rather than assumed away.
- **Trade-off accepted**: a warning whose wording changes to stop naming its parameter silently
  loses its link. That is a weaker failure than a stale pair table, which keeps a link and points
  it at the wrong place.

## 289. The health control shows the four numbers something measures, and invents none (v0.16.4)

- **Decision** (decision 2): the navbar's health control shows **queue depth**, **p95 latency**,
  the **derived trap rate** with its window, and the **receiver's denied/dropped counters**, with
  one summary word derived from them. CPU, RAM, disk and the ten-minute sparkline are **deferred to
  v0.16.5**, which is the release that owns a stored series.
- **Reason**: `/api/stats` already serves every number above and the console already renders them
  on one screen — the shape that made v0.15.2's health work cheap twice. A host figure has no
  source: `psutil` is a dependency and directive 9 forbids it, `/proc` is Linux-only and would put
  a platform assumption in a product that has none, and `resource.getrusage` measures this process
  rather than the host an operator is asking about.
- **Measured**: `grep -rn "psutil\|import resource\|getrusage\|/proc/" src/` returns **nothing** —
  so the alternative is not "read what is there", it is "add a source". A health control that
  invents a number is worse than one showing four true ones.
- **Trade-off accepted**: an operator asking *"is the box out of memory"* still cannot answer it
  here. The honest reply is that this appliance has never measured that, and the control says which
  four things it does measure rather than implying it measures the machine.

## 290. The sidebar's state is a cookie, because the theme's already is (v0.16.4)

- **Decision** (decision 3): `ncn_nav`, `SameSite=Strict`, `Path=/`, one year, holding a value from
  the closed set `{"expanded", "collapsed"}` and validated on read. Below 1100 px the sidebar is a
  horizontal strip and the preference is not read at all.
- **Reason**: `tests/test_security_ui.py` asserts `"localStorage" not in app_js`, and v0.15.3
  settled the identical question for the theme (ADR #172). Inventing a second persistence mechanism
  for a second preference is how a console comes to have two answers to *"where do preferences
  live"*. The threat model is the theme's, unchanged: a hostile cookie can at worst select a
  supported sidebar state.
- **Why not a per-user row**: a schema question, a migration and a round trip, for a preference
  that is per-**device** rather than per-account — the same operator wants it collapsed on their
  phone and expanded on the wall. Directive 10 prefers zero migrations and this one would be wrong
  even if it were free.
- **Measured**: at 390 px the shell spends **360 px of an 844 px viewport** before the work area
  starts — a 48 px nav strip, a 126 px top bar wrapped onto four rows, and 187 px of banners. 43 %
  of the phone, on the screen an operator opens first.

## 291. Every gesture stays in every status; what moves is prominence, keyed on JUDGED (v0.16.4)

- **Decision** (decision 4): no gesture is removed from any status. The card derives
  `judged` — whether this situation's history already contains a kind in `ASSERTING_KINDS` — and a
  judged situation puts Confirm/Split and the restructure block behind one **Adjust the grouping**
  disclosure that names what was already recorded, by whom and when. An unjudged one renders them
  as it does today.
- **Correcting the brief.** §I.4 says *"the restructure block renders the same on every status."*
  Measured in a browser, it does not: `card.js` already gates it on `detail.status !== "resolved"`,
  and Close is already hidden there too. What is true is that `new` and `open` are identical and
  that a judged situation looks exactly like an unjudged one.
- **Why `judged` and not `status`.** `open` means *"an operator is working it"* (#254) and is
  reachable by a **rename** or a bare promote, neither of which asserts anything about the
  grouping — v0.16.2 registered that promoting and affirming are two acts. Hiding Confirm under
  `open` would break the ordinary path (promote, investigate, then judge) for the sake of a status
  that does not mean what the brief reads it as.
- **What `resolved` offers, settled by measurement rather than by preference.** The server accepts
  a verdict on a resolved situation (`confirm` **200**, `split` **200**) and refuses all three
  restructuring gestures (`operator_split`, `merge`, `move` — **409**, *"that situation has
  resolved; reload the card"*). Control, the same calls on a live situation: **200**. The console
  therefore keeps confirm and split there and keeps merge/move hidden — it agrees with the server
  instead of inventing a second rule.
- **What this forecloses, stated**: nothing on the evidence side — the review path is the live path,
  one click behind a disclosure. On the correction side, an operator reviewing history still cannot
  re-shape a resolved grouping; reopening is a decision nobody has made (#254) and it is a ROADMAP
  line, not a side effect of a click. Also measured: a confirm on a resolved situation leaves
  `status = resolved`, because `promote_situation` is `WHERE status='new'`.
- **`ASSERTING_KINDS` is mirrored, not restated**: `situation_events.py` holds the literal and
  `format.js` holds its mirror, with a guard that reads both files and fails if they disagree.

## 292. F105: the vendor column is deleted, because deriving one is a different question (v0.16.4)

- **Decision** (decision 5): `device.vendor` and `ne.vendor` stop being read. The graph's
  busiest-elements table loses its **vendor** column, the entity card loses `ne.vendor`, and the
  three reads that select the column stop selecting it. `device_vendor` — served on every alarm row
  and rendered by nothing — goes with them.
- **Reason**: the tooltip was the tell. *"Inferred from the enterprise arc of the OID"* describes
  `alarm_class`, a different table; it was copied from the screen where it is true. An operator
  reads an empty vendor as *"the appliance could not identify this device"* when the truth is
  *"nothing ever tried"* — the exact failure `format.js`'s own header forbids for severity.
- **Measured, after replaying all ten corpus scenarios**: `device (25, 0)` and `ne (25, 0)` — 25
  rows each, **zero** vendors, after **2 252** alarms. **Control**: the same replay's 48 alarm
  classes resolve a vendor from their enterprise arc for **46**. So the appliance can derive a
  vendor *for a trap*; it has never had one *for a device*.
- **Why not derive it**: an NE's vendor from the enterprise arcs of the traps it sends is a
  correlation question — which arc wins when an NE emits three vendors' traps, and what a wrong
  answer costs a grouping. That is not shell work, and inventing it here would be a feature hidden
  in a layout release. **ROADMAP**, with the measurement above as its starting point.
- **No migration.** The columns stay in the schema unread. Dropping them is an `ALTER` on the two
  busiest tables to remove two always-NULL columns, and directive 10 prefers zero — the cost of the
  defect is what an operator *reads*, and nothing reads them now.

## 293. One actions cell, and the columns an operator scans stay columns (v0.16.4)

- **Decision** (decision 6): the member row's three declaration controls and the hand-clear collapse
  into **one trailing actions cell**; the mark checkbox keeps its own leading column and reaches the
  tap floor; the frozen-updates count becomes a symbol. An editor's row goes from **eleven** columns
  to **six** — the six a viewer already has, plus mark and actions.
- **Correcting the brief.** §I.3 and `releases.md` both say *"nine columns for an editor"*. Measured
  in a browser at all three widths it is **eleven**: `mark, device, nameNe, class, nameClass,
  instance, severity, declareSev, count, state, clear`. Nine was true before v0.16.3 added the third
  declaration column, and the note was written from the earlier count.
- **Measured, the reason it matters**: at 390 px the editor's table is **942 px** wide in a **340 px**
  box — **602 px** of horizontal scroll. At 820 px it is still **172 px** over. A viewer's six-column
  table overflows by 270 px at 390 and fits at 820, so the whole of the difference is the five
  editor-only columns.
- **What was rejected, and why**: *dropping columns by priority* — refused by #237 and still refused:
  an operator cannot tell a dropped column from an empty one, and these carry evidence. *A card
  layout below a breakpoint* — refused: the vertical scan down aligned numerals is why these tables
  are dense, and `.cards-below-720` exists for tables whose rows are facts, which this one's are not.
  *A second table for the editor's controls* — refused: it separates the control from the row it is
  about, which is the whole reason v0.16.3 put it there.
- **Trade-off accepted**: three declarations behind one cell is one more click than three cells were,
  on rows an operator declares on rarely and scans constantly. Every one stays reachable at every
  width above the tap floor, which is directive 2 and does not bend.
- **What the change measured, after**: eleven columns to **eight**; the editor's table from 942 px
  to **717 px**, so the overflow at 390 px falls from 602 to 377 and at **820 px reaches zero** —
  the member table fits a tablet for the first time. Controls below the 28 px floor: **72 to 0**.
- **F109, found by the same measurement and fixed here**: #237's frozen first column keeps the
  row's identity *"beside whatever the operator scrolled to"*, and the first column is the mark
  checkbox for an editor. Scrolled fully right at 390 px, a viewer's frozen cell read
  `127.0.0.0/24` and an editor's read **nothing at all**. The member table now freezes the mark and
  the device, with the mark column at a declared 44 px so the second offset is a number this
  stylesheet knows rather than one it hopes for.

## 294. One timestamp format, the browser's zone, and the offset always visible (v0.16.4)

- **Decision** (decision 7): every absolute timestamp renders `YYYY-MM-DD HH:MM:SS ±HH:MM` — the
  browser's zone, with its **offset from UTC in the text**, not only in a `title`. The IANA zone
  name stays in the `title` and is stated once, visibly, in the shell. Relative forms (*"4m ago"*)
  and the `.age` badges are zone-free by nature and are unchanged. No operator-chosen zone.
- **Measured**: nine timestamp surfaces render a time today and **zero** name a zone in visible
  text. `TIMEZONE` is referenced in exactly one place — an `overview.js` `title=` — so even there it
  is hover-only, which on the phone half of this release means it does not exist.
- **Why a fixed, sortable format rather than `toLocaleString()`**: the operator is correlating this
  console against a syslog in another window. `9/6/2026, 2:32:07 PM` and `06/09/2026 14:32:07` are
  the same instant written two ways by two browsers, and neither says which. An ISO-shaped stamp
  with an explicit offset is one string, comparable by eye and by sort.
- **Why the browser's zone and not a preference**: a chosen zone is a per-user row, a migration and
  a settings surface, for a value the browser already knows correctly. Naming the offset removes the
  ambiguity that the ask is actually about; choosing a different zone is a convenience on top of it.
  **ROADMAP.**
- **Trade-off accepted**: six characters per timestamp in dense tables. Taken, because an unlabelled
  `14:32:07` is the single cheapest way to make two windows disagree by an hour during an incident.

## 295. The replay surface is a make target and one documented line (v0.16.4)

- **Decision** (decision 8): `make replay` gains a `SCENARIO` variable defaulting to `fiber_cut`,
  `make replay-list` prints what is available, and `docs/operate.md` carries the one-liner. No
  harness, no scenario DSL wrapper, no container.
- **Reason**: `make replay` already existed and was pinned to one fixture, so an operator who wanted
  a different scenario had to know `eval/corpus/` exists, that its files are JSON, and that
  `tools/trap_replay.py` takes a path. The gap the maintainer named is knowing the tree, and a
  variable plus a listing target closes exactly that.
- **Why not more**: `eval/scenario_dsl.py` and `tests/test_operation.py` already exist and the ask
  is ergonomics. Part VII rule 4 forbids the framework, and a wrapper around two tools that already
  work would be a third thing to keep in step with both.
- **Measured**: ten corpus scenarios and three DSL scenarios are reachable today; before this
  change one of the thirteen had a make target.

## 296. The allowlist warning names how many entries, not which (v0.16.4, F107)

- **Decision**: `receiver_warnings` says *"the trap allowlist (N entr(y|ies))"* instead of
  interpolating the allowlist, and points at Settings, where an admin who may act on it reads the
  value. The text is otherwise unchanged and the warning still fires on the same condition.
- **Reason**: `stats.read` is a **viewer** capability and the warning list passes through no
  shaping, so the estate's management prefixes reached every reader whose graph is coarsened to
  `/24` in the same session. F9 records that the allowlist reveals security posture and #227 already
  settled the identical question for the boot banner — *"a count answers 'did it load what I set'
  without publishing the estate's addressing"*. The same sentence decides this.
- **Why not shape the warning instead**: `coarsen_situation_name` is whitespace-token-wise and an
  allowlist is one comma-joined token; making the coarsener comma-aware would widen a rule that
  every other caller relies on being narrow. Removing what should never have been published is
  smaller than teaching a coarsener a new grammar.
- **Measured**: viewer receives `graph ip: 127.0.0.0/24` and, before the change, the literal
  `10.20.30.0/24,192.168.77.5` in `stats.warnings` of the same session. **Control**: with
  `denied = 0` the string is absent, so it is the warning and not the coarsener.
- **Not fixed here**: the stale-situation count is computed over the whole estate and reaches a
  scoped viewer unchanged — F32's oracle through the same unshaped key. It is a per-scope count
  taken where the sweep runs, which is engine work; **F107**, open.

## 297. The Situations screen re-reads its route, using the comparison that already exists (v0.16.4)

- **Decision** (F108): `Situations.componentDidUpdate` compares `JSON.stringify(props.params)` with
  the previous render's and, when it changed, pins and opens the newly named situation — the same
  route-key comparison `widgets.Loader` has used since v0.13.0, not a second one.
- **Reason**: a hash change inside one view is a same-document navigation, so the component is not
  remounted and the deep link was read once and never again. Measured: the address bar reads
  `#/situations/41` while the card for 38 is the one still open, silently.
- **Why the existing comparison rather than a new field**: `Loader.routeKey` is the registered
  answer to *"did the route's parameters change"* and it is one line away. Writing a second one is
  how two screens come to disagree about what a route change is.
- **Trade-off accepted**: the pin set grows by one entry per permalink followed in a visit, which is
  what #267 already specifies — a card an operator asked for stays where they are looking until they
  collapse it or pick a tab.

## 298. Two limits that fail in opposite ways, and the compose file says which (v0.16.4)

- **Decision**: `docker-compose.yml` gains `deploy.resources` — **1.0 CPU** and **512 MiB**, with
  0.25 CPU and 128 MiB reserved — and `docs/install.md` states **what happens when each is hit**
  rather than only what each is set to.
- **Reason the consequence is the deliverable and not the number**: the two fail in completely
  different ways. Memory is an **OOM kill**: `restart: unless-stopped` brings the process back and
  the WAL means the database survives, but every trap in flight is lost **and no ingest gap is
  recorded**, because the gap counter lives in the process that died. That is the one failure this
  appliance cannot account for afterwards. CPU is a **throttle**: correlation falls behind, the
  queue grows, `queue_depth` climbs in the health control, and overflow *is* counted as a gap.
  Visible and recoverable. So the guidance is *raise memory before CPU* — one costs latency you can
  see, the other costs traps you cannot.
- **Where the numbers come from**: the appliance is one asyncio process, one SQLite file, one
  bounded queue. `tests/test_perf.py::burst` drives 100 000 traps in a second through the real
  path; 512 MiB is about four times that and leaves the page cache room. One CPU is what a single
  event loop is bounded by anyway.
- **Trade-off accepted**: a limit that is too generous protects the host less. Taken deliberately —
  the failure mode of a tight memory limit on a trap collector is silent data loss, and this
  project would rather bound the blast radius of a runaway than the appliance's ordinary work.

## 299. Bug 2 is a family, and the guard is narrow on purpose (v0.16.4, F110)

- **Decision**: one guard, matching **prose followed by an inline element across a newline** —
  Bug 2's exact shape — and deliberately *not* matching element-to-element, which is textually
  identical and usually correct.
- **Reason**: `htm` drops a whitespace-only run between a text node and an element. Scanning for
  the shape found three more instances beyond the reported one, two pre-existing on Settings and
  the audit screen, and **one written by this release** in the timeline's own new zone caption —
  three commits after repairing Bug 2. That is the measurement of how easy it is to write.
- **Why not the wider rule**: twenty element-to-element sites exist and nineteen are correct,
  because the container is a flex row whose `gap` separates them. A guard flagging those would be
  noise, and noise is how a guard stops being read — which is the failure F92, F98 and F103 each
  arrived at by a different route.
- **Measured**: 4 sites repaired, 20 element-to-element sites left alone, 0 false positives. The
  control is `views/parts/model.js:136`, whose template shape is identical and whose rendering is
  correct because the next span's own text starts with a space.

# v0.16.5 — the shell, corrected

## 300. CPU, memory and storage are three stdlib reads, not a dependency (v0.16.5)

- **Decision**: `engine/operate/resources.py` samples the host directly — `/proc/stat` differenced
  for CPU, the cgroup's `memory.current`/`memory.max` (falling back to `/proc/meminfo`) for memory,
  `os.statvfs` on the database's directory for storage — and `/api/stats` carries the current
  reading plus three two-hour series.
- **Reason**: #289 refused these on the ground that *"the alternative to showing four true numbers
  is not 'read what is there', it is 'add a source'"*. **That premise was wrong and this release
  measured it**: all three are readable with the standard library, so the runtime dependency count
  is still **five** and there is still no `psutil`.
- **cgroup first**: v0.16.4's compose file caps the container at 512 MiB (#298). Inside it,
  `/proc/meminfo` reports the **host's** 16 GiB, so a panel reading it would report 15 GiB free
  while the kernel prepares to OOM-kill the process. Each reading names its source.
- **What #289 keeps**: never invent a number. A metric the host will not give up renders `—` and
  says "not measured", never `0%`, and a gap in a series **breaks** the sparkline rather than being
  drawn through. Both are guarded by DOM tests over a fixture derived from the sampler itself.
- **Trade-off**: a supervised 30-second loop and a 240-sample ring per metric — about 6 kB of
  process memory, lost on restart. A durable series needs a table and a migration, and a two-hour
  window does not justify one.
- **Measured**: panel text **320 characters → 157**; 49 words of qualifier prose → three meters.

## 301. The bulk clear names its set by situation, and stays in the alarm namespace (v0.16.5)

- **Decision**: `POST /api/alarms/clear` taking `{situation_id, only_ids?}`. It clears every active
  member of that situation the caller can see, writes one `alarm.clear` row per alarm exactly as
  the single-alarm route does, and one `alarm.clear_all` row for the batch.
- **Why not a list of alarm ids**: it would be an **existence oracle**. A scoped editor could post
  ids they cannot see and read the answer off the count. Deriving the set from
  `situation_members` minus `hidden_member_ids` means the route can only ever act on — or count —
  rows the caller was already served. `only_ids` **intersects** and can never widen.
- **Why not `/api/situations/{sid}/clear`**: `annotate.clear_alarm` already states the rule — a
  clear is a fact about an *alarm's lifecycle*, and the correlation namespace would express, as a
  URL, the misreading `PREREGISTRATION-0.16.0.md` §1 exists to prevent. Bulk does not change what
  the gesture means, so it does not get to change where it lives.
- **Same capability, `alarm.clear`**: a second one would let an operator hold one and not the other
  over an act with one meaning. `manual_clear` stays outside `ASSERTING_KINDS`, so no number of
  these reaches a training row.
- **Measured**: the largest corpus situation holds **1 051** members; the client loop this replaces
  would have been 1 051 requests and 1 051 transactions, with no defined state on a partial failure.

## 302. The tick and the target are separate sizes (v0.16.5)

- **Decision**: the `input` keeps `--tap` (28 px) on both edges and is the hit area; `::before`
  draws the box at `--glyph`, which is **18 px where there is a mouse** and the full 28 px where
  there is not.
- **Reason**: F103's repair set `width`/`height` to `--tap`, which fixed the target and overshot
  the glyph — 28 px of drawn checkbox in a 39 px row. Shrinking the input would reopen F103.
- **The attempt that failed, kept because it looks right**: `box-sizing: content-box` with
  `width: 18px; padding: 5px` should give an 18 px glyph in a 28 px border box. Chromium measured
  **`padding: 0px`, hit area 18×28** — a native control at `appearance: auto` is laid out by the
  engine's widget code and **discards padding**. Hence `appearance: none` and a drawn box.
- **Not a `data:` URI for the tick**: `img-src 'self'` in this appliance's CSP does not permit one,
  and a silently blocked background is a checkbox with no tick. Two rotated borders instead.
- **Measured**: hit area **28×28 at every width and both pointer types**, corner clicks toggle,
  drawn glyph 18 px on a mouse; row height 43 px → 39 px.

## 303. The health control opens on hover; the bell does not (v0.16.5)

- **Decision**: hover opens the health panel behind `(hover: hover) and (pointer: fine)`, with a
  120 ms open delay and a 260 ms close delay. The bell opens on click only. Both still open on
  click at every width, and a click **pins** the panel against the pointer wandering off.
- **Reason**: health is a glance — the operator wants to confirm the appliance is fine and carry
  on, and a click for that is a tax on the common case. A warning is something they will act on,
  and opening that panel by crossing it while reading the work area is an interruption nobody asked
  for.
- **Why the media query is not optional**: a touch browser synthesises a hover from the tap that is
  also the click, so without it the panel opens on hover and the click closes it again — a control
  that visibly does nothing.
- **Why both delays**: 120 ms so a pointer crossing the bar does not fling panels open; 260 ms
  because reaching the panel means leaving the 28 px opener, and a panel that vanishes on the way
  cannot be read.
- **Measured**: opens on hover, survives the pointer entering the panel, closes on leave, the bell
  ignores hover, a pinned panel survives leaving, Escape closes it, and hover works again after —
  eleven assertions in a driven browser.

# v0.16.6 — the evidence screens

## 304. The Overview's reading order, and the prose the charts replaced (v0.16.6)

- **Decision** (decision 1): five bands, top to bottom, answering five questions in the order an
  operator asks them: **(1) what is happening** — situations and alarms over time; **(2) where** —
  the estate map; **(3) which element is worst** — elements by active alarms; **(4) is the
  appliance itself keeping up** — CPU, memory, storage and queue depth as series; **(5) what has it
  learned** — the two learned counters. The open-situations list closes the live band and the two
  on-demand tiles stay beneath it.
- **What left**: the Overview's own `Health` component — seven tiles, two headings and two
  paragraphs — and the paragraph pointing at five offline reports. The receiver's five counters
  **did not leave**; they became one secondary line, which is the shape #300 already chose for the
  health panel's correlation counters.
- **Reason**: *"open the web application and immediately understand what is happening."* A count of
  active alarms cannot say whether it is a burst or a trickle, and that is the first thing an
  operator needs. A column series says it without being read.
- **Why the host charts appear here as well as in the top bar**: the control's sparkline is 104 x 22
  px and carries no axis. The same three metrics at full width carry one, and the top bar keeps the
  glance. One vocabulary, two sizes — never two implementations (`app/charts.js`).
- **Measured** in Chromium against a live appliance holding 1 976 replayed traps, as admin, before:
  **11 paragraphs, 172 words, 11 stat tiles, 0 charts**, and the screen **1 521 px tall at 390 px —
  1.80 viewports of scrolling** (1 215 px at 820, 1 073 px at 1440).

## 305. Three chart types, reused everywhere, and an interval is not one of them (v0.16.6)

- **Decision** (decision 2): three, and every chart in the console is one of them. **`Series`** — a
  time axis carrying `line` or `column` marks. **`Bars`** — horizontal categorical magnitudes, the
  value printed as text beside each bar. **`Map`** — a deterministic grid, one cell per element.
- **The ceiling is the decision.** Two marks inside `Series` rather than two types, because "line or
  columns over time" is one question asked two ways and the timeline's own chart-type control
  (decision 8) is exactly that choice.
- **The fourth candidate was refused**: a dot-and-interval chart for the four named quantities. An
  interval of `0.0123 [0.0011, 0.0456]` has to be *read*, not eyeballed, at 390 px; and four of them
  drawn on one pair of axes is a picture that invites the composition
  `PREREGISTRATION-0.10.0.md` §5 forbids. They keep the table `views/parts/verdict.js` already
  gives them, and what this release adds beside it is each quantity's value **over decisions**,
  which is a `Series` and is four separate small charts rather than one.
- **Trade-off accepted**: an estate of thousands of elements will outgrow one `Map` cell per
  element. The cap is stated on screen and the remainder counted, rather than the grid becoming
  unreadable in silence.
- **Measured**: the three cover **11 of the 11** charts this release draws; none needed a fourth.

## 306. A series comes from the read the console already makes, at a limit the route already accepts (v0.16.6)

- **Decision** (decision 3): **no new route and no new route parameter.** The host series come from
  `/api/stats.resources`, already on every poll. Situations over time comes from
  `GET /api/situations?limit=500` — a bound the handler already clamps at 500. Alarms over time
  comes from `GET /api/timeline?since=…&limit=1000`, whose parameters v0.16.1 registered. Queue
  depth and p95 come from a **bounded client-side ring**, on #222's precedent for the trap rate:
  the appliance serves the counter and the client keeps its own short history and says so.
- **Every series' axis is the span it actually covers**, derived from the oldest datum returned and
  never from the window that was requested. That is the honesty mechanism, and it is structural: a
  reader who asks for seven days and is shown sixteen seconds has been told so by the axis.
- **Measured** on a live appliance holding 1 976 traps and **181 750** `dataset_pair` rows:
  `/api/stats` **4.1 ms**, `/api/situations?limit=500` **2.5 ms**, `/api/timeline?limit=1000`
  **8.3 ms**, `/api/graph` 3.8 ms, `/api/promotion` 4.3 ms — and
  `/api/dataset/retention` **32.6 ms**, which is the one that stays behind the on-demand control it
  already had.
- **Measured, and it is why the axis rule exists**: `/api/timeline?limit=1000` came back **full —
  1 000 marks spanning 15.6 seconds** — on this corpus. A chart titled *"last 7 days"* drawn from
  that page would have been wrong on its first render, on the appliance this release was built
  against.

## 307. Hand-written SVG for every chart this release adds; d3 stays exactly where it is (v0.16.6)

- **Decision** (decision 4): every new chart is hand-written SVG in `app/charts.js`. d3 keeps the
  force graph and the timeline scatter it already draws, and gains nothing.
- **Reason**: the harness substitutes a recording double for d3, so a d3 chart is invisible to every
  assertion in this repository, and `health.js` has proved since v0.16.5 that the alternative works
  — including the part that matters, a gap that breaks the line.
- **Measured**, with two controls in the same rendered document: descendants of `<svg #graph>` =
  **0** and of `<svg #timeline>` = **0**, while that same document carries **21 hand-written
  `<svg>` elements and 42 `<path>`s** from `icons.js`, and `health.js`'s sparkline reports a series
  holding one `null` as **two polyline runs** (`"0.0,21.6 25.0,21.1"`, `"75.0,20.6 100.0,20.2"`).
  The zero is a property of d3, not of the harness.
- **What this closes and what it does not**: the estate map is hand-written, so the Graph screen's
  *second* projection is executed by tests where its first is not. The force drawing is still
  executed by nothing, and that sentence stays in `views/graph.js` and in the report.

## 308. Evidence records the gap and draws what exists (v0.16.6)

- **Decision** (decision 5): **no training-metrics table, no migration, no pre-registration
  amendment.** The screen draws the verdict over time as its three states, each decision's four
  named quantities **uncomposed**, the seal's query count over decisions, the trigger census, and
  the retention census. `INSUFFICIENT_EVIDENCE` is a rendered state with its own wording, never an
  empty chart.
- **Recorded as *cannot be drawn***, in `docs/plans/releases.md`, with what a later release would
  need: a **loss curve**, a **residual distribution**, and **fold results**.
- **Measured**: `challenger_run` has 24 columns and **not one** holds a per-iteration loss, a
  residual or a convergence trace — `iterations`, `learning_rate` and `fit_seconds` are a count and
  two durations. **No module under `src/` mentions `shadow_opinion` and an `/api/` path**: migration
  `0009`'s posture is *no read below admin, on any route, in any format, ever*, and v0.9.0 added no
  route, so a residual chart is a security decision before it is a chart. `evaluation_fold` holds
  `(run_id, incident_id, repeat, fold)` — membership, not results.
- **What was found instead, and it is the correction to my own brief**: `promotion.metrics` already
  holds *"the four named quantities with clustered intervals, both arms"* per decision, and
  `promotion.decided_at` gives them a time axis. *"Which model is winning over time"* is a render,
  not a migration. `0013`'s own column comment is where that was written down.
- **Trade-off accepted**: on this corpus every verdict is `INSUFFICIENT_EVIDENCE` and the series is
  one flat band. That is the measurement, and a screen that made it look like more would be the
  triumphant number Appendix B names.

## 309. Urgency is animated in CSS, and motion is never the only encoding (v0.16.6)

- **Decision** (decision 6): a heavily-alarming mark gets a CSS `@keyframes` pulse **and** a static
  second encoding — a ring whose stroke width follows the load — **and** the exact count in its
  `<title>` and in the table beside it. Any one of the three carries the fact alone.
- **Why the animation lives in the stylesheet**: `style.css` already ends with
  `@media (prefers-reduced-motion: reduce) { * { animation: none !important } }`, so a CSS animation
  honours the preference **by construction** and a guard can assert it by reading one file. A
  JS-driven animation would have had to re-implement that rule and could not be checked against it.
- **Reason for the static encoding**: an urgency carried only by motion fails for the same operator
  colour-alone fails for, and #277's three-encoding rule for severity is the same rule.
- **Measured** in Chromium: with `prefers-reduced-motion: reduce`, `animationName` is `none` on
  every urgent mark; without it, the pulse runs. The ring is 3 px against 1 px at both settings, so
  the mark is distinguishable with motion off.

## 310. The second projection is a deterministic estate map, because the force graph cannot compare two elements (v0.16.6)

- **Decision** (decision 7): one more projection, not two — an **ordered grid, one cell per
  element**, cell area and tone following active alarms, sorted by load then by id. It is the
  Overview's network map and the Graph screen's second projection: one primitive in two places,
  which is decision 2's ceiling doing its job.
- **The question it answers that the first cannot**: *is this one element or the whole estate?* The
  force graph answers *which elements are related* and is the right drawing for that. It cannot
  answer this one for two independent reasons, and both are measured.
- **Measured — the radius saturates**: `min(24, 7 + 2.5 * sqrt(active_alarms))` reaches its ceiling
  at **47 active alarms** (F77 set that ceiling deliberately). On this corpus `127.0.0.1` carries
  **1 359** active alarms and `127.0.0.4` carries **501** — 2.7 times apart — and **both draw at
  exactly 24.0 px**. The one screen built to say which host is worst cannot distinguish them.
- **Measured — the layout is not deterministic**: node positions come from a force simulation with
  drag and a re-centring force, so two glances at an unchanged estate do not agree. The grid is a
  pure function of the payload, which is what lets an operator compare this morning with now.
- **Trade-off accepted**: the map shows adjacency of *load*, not of topology. It is labelled as
  such, and the affinity drawing stays where it is rather than being replaced.

## 311. The timeline's configuration lives in the URL, and the scope-bearing half stays in SQL (v0.16.6)

- **Decision** (decision 8): element, window, chart type, depth and combine/separate are **query
  parameters on `#/timeline`**, read on arrival and written on every change, so the configured
  screen is a permalink.
- **Why not a stored preference**: a per-user row and a migration — which is exactly the answer
  #294 gave for an operator-chosen timezone — for a value a URL already carries. Why not component
  state: v0.16.4 measured what that costs on the screen next door (F108), and a configuration
  nobody can send to a colleague during an incident is half a feature.
- **The split that matters, and it is F35/F38's**: `ne`, `win` and `depth` become `ne_id`, `since`
  and `limit` and are **applied in the query**; `chart` and `split` are presentational choices over
  the rows the server already returned, and they say so. The element filter is never applied at
  render — v0.7.0 compared a rendered `COALESCE(label, ip)` against a scope's address set, and a
  display string is never an authorization key.
- **Demonstrated red**: an injection that filters by `ne` in the render instead of the query turns
  `test_the_timeline_element_filter_is_a_query_filter` red; the control is the window filter
  applied the same way, which stays green because it is not scope-bearing.
- **Measured**: `/api/timeline` already accepted `ne_id`, `since`, `until` and `limit`; this release
  adds **no route parameter** and begins sending `until`, which was served and never used.

## 312. Severity is five bands and two kinds of not-knowing, and the unplaced band is the headline (v0.16.7)

- **Decision** (decision 1): the Overview's first band counts **active** alarms into the bands
  `app/format.js` already renders — `critical`, `major`, `minor`, `low` — plus **`indeterminate`**
  (the vocabulary's own rank 4, a placement on no scale) and **`unplaced`** (nothing known). Six
  cells, never five, and `unplaced` is a cell of the same kind as the others rather than a footnote.
- **The unplaced band is never summed into a total that implies placement.** The panel prints
  *"N active alarms, M placed"* and the two numbers are different numbers. A band the appliance
  cannot reach renders its count, never `0`; a band it can reach and finds empty renders `0`.
- **Reason**: `engine/correlate/severity.py` refuses to name a severity two independent tests have
  not confirmed, and that refusal is the product working. A panel that folds the refusals into a
  total, or draws four zeros beside them, spends the honesty the engine paid for. **The failure
  mode is not a missing feature; it is a confident one.**
- **A seventh state is named rather than placed**: a learned `int`-kind rank outside the bundled
  vocabulary (F99) is a vendor's own numbering, and placing it needs *that NE's* whole rank set,
  which an aggregate does not have. Those alarms count as **`vendor_scaled`** and the panel says so.
  Placing them here would let the panel and the alarm's own pill disagree about the same alarm.
- **Trade-off accepted**: six cells is more than four, and on a corpus where five are empty the
  panel is mostly zeros and one large number. That is the true picture of a zero-config appliance on
  its first day, and it is the picture the maintainer has never been shown.
- **Measured**, ten scenarios replayed separately through real UDP into ten fresh databases:
  **2 119 alarms, 2 119 with `severity IS NULL`** — `background_noise` 24, `camera_nvr` 300,
  `chassis_card_fail` 99, `decoy_varbinds` 240, `dual_incident` 8, `fiber_cut` 8, `flapping_noise`
  1, `olt_storm` 501, `pon_dying_gasp` 926, `pon_pon_port_down` 12. **No scenario produces one
  confirmed severity.** The three-scenario estate this release is driven against holds **1 716
  alarms, 1 716 unplaced**.

## 313. Severity over time cannot be drawn, and what a later release needs is named (v0.16.7)

- **Decision** (decision 2): **no severity-over-time chart.** The refusal is recorded in
  `docs/plans/releases.md` with the column, the window and the route parameter a later release
  needs, which is the fifth time this project has answered a chart question with *"not yet"*.
- **Reason**: two independent blockers, either of which alone is fatal. **(a) There is no severity
  to plot** — see #312. **(b) There is no time to plot it against**: `alarm.first_seen` across the
  whole three-scenario estate spans **1.14 seconds** for 1 716 alarms, and `alarm.cleared_at` is
  non-null on **0** of them. A chart labelled *"last 24 hours"* over that data would draw one column
  and call it a day.
- **What a later release needs**, stated so it is not rediscovered: `SELECT severity_rank,
  COUNT(*) FROM alarm WHERE first_seen >= ? GROUP BY severity_rank, bucket` — the column is
  **`alarm.first_seen`**, the window is a **route parameter** on `/api/stats` or a new read, and the
  precondition is a corpus whose alarms **clear**, because an active-only corpus has no lifetime.
- **Trade-off accepted**: the maintainer asked for severity *"as a number and over time"* and this
  release ships only the number. Half the ask, honestly, beats all of it with the time axis
  invented.
- **Measured**: `MIN(first_seen)` 1789311053.91, `MAX(first_seen)` 1789311055.05 — **1.14 s**;
  `COUNT(cleared_at)` = **0** of 1 716.

## 314. Why no shipped scenario can produce a severity: nothing clears (v0.16.7)

- **Decision**: record the cause rather than weaken the gate. `SEVERITY_MIN_CLOSED = 50` stays.
- **Reason**: the severity learner's second gate, `confirm_ordinality`, validates a candidate
  ranking against **observed alarm lifetimes**, and a lifetime needs a close. The corpus closes
  **one alarm in ten scenarios**. So severity is unknowable here not because the vocabulary is
  missing but because **the corpus never lets anything end** — which is a property of the corpus,
  not of the learner, and lowering the gate to make a chart draw would be fabricating the very
  ordering the module exists to refuse.
- **Measured**: `varbind_profile.role` across all ten scenarios holds only `NULL` and `entity` —
  **never `severity`**, so no candidate is ever even nominated. Closed alarms: `flapping_noise` 1,
  every other scenario **0**. Varbind rows reaching `SEVERITY_MIN_OBS = 200`: 9 on the
  three-scenario estate, so gate one is within reach and gate two is not.
- **What a later release needs**: a corpus scenario in which alarms clear — `eval/corpus/` has ten
  and `flapping_noise` is the only one that closes anything. v0.17.0's corpus work.

## 315. A declaration does not fill `alarm.severity`, and the census resolves it at read time (v0.16.7)

- **Decision**: the census reads **the declared severity of the alarm's class first, then the
  learned severity of the alarm**, which is the precedence `app/format.js::severity` has applied
  since v0.16.3. One `LEFT JOIN` onto `label`, never a second rule.
- **Reason**: v0.16.3 stores an operator's severity as `label(kind='severity', target_id=<class>,
  qualifier='')` and **never writes `alarm.severity`** — precedence is a read-time decision so that
  a disagreement between an operator and the appliance survives as evidence (#284). A census that
  read the column alone would report an operator's own declaration as unplaced.
- **Trade-off accepted**: the declaration is per **alarm class**, so declaring one severity moves
  every active alarm of that class at once. That is what the declaration means, and the panel's
  source line says the count is resolved declared-first.
- **Measured**, end to end against a booted appliance: `POST /api/labels {kind: severity, id: 1,
  label: critical}` → `200 {"status":"labelled"}`; `alarm.severity` afterwards: **1 716 of 1 716
  still NULL**; the resolved census afterwards: **critical 1, unplaced 1 715**. Neither back-filled
  nor applied to new alarms — the column is never written by the declaration path at all.

## 316. The census is one more query on `/api/stats`, not a new route (v0.16.7)

- **Decision** (decision 7): `/api/stats` gains a nested **`severity`** object. **No new route, no
  new route parameter, no migration.**
- **Reason**: `/api/stats` is the single read the Overview already makes on every poll, and it
  already carries four nested members (`receiver`, `resources`, `warnings`, `ingest_gaps`) beside
  its ten scalars. A second route would be a second round trip on the screen that must paint
  fastest, and a second thing to authorise, for a number that is read at exactly the same moment as
  the ten already there. `store/read_models.stats()` is a list of literal `COUNT(*)` statements over
  small tables; this is the same shape three previous releases used.
- **Trade-off accepted**: `/api/stats` grows a fifth nested member, and the route's response is
  measurably larger for clients that do not draw the panel. The alternative was measured and is
  worse.
- **Measured** on the 1 716-alarm estate, 25 runs each: the learned-only `GROUP BY` at **0.387 ms**
  median (0.545 ms max); the resolved query, with the `label` join the decision above requires, at
  **0.563 ms** median (0.740 ms max). Plan: `SEARCH a USING INDEX idx_alarm_status`, `SEARCH s USING
  INDEX sqlite_autoindex_label_1 LEFT-JOIN`, one temp B-tree for the grouping. The route's other
  seven counts are unchanged and every key it already served keeps its name and type.

## 317. Hand-written SVG again, and the Overview links to the force graph rather than embedding it (v0.16.7)

- **Decision** (decisions 3 and 5): everything this release draws is **hand-written**, reusing
  `app/charts.js`'s three types. **No topology projection is added to the Overview**; the estate map
  keeps *"where"* and gains a visible link to the Graph screen, which owns the force scene.
- **Reason for the link rather than a second projection**: #310 already put a deterministic
  projection on the Overview because the force graph cannot compare two elements. Adding a third
  drawing of the same two tables would answer no question the first two do not — and the d3 scene is
  invisible to every assertion in this repository, because `tests/domharness/env.mjs` substitutes a
  recording double for d3. Embedding it would double the untested surface to say something already
  said.
- **Measured**, on the three-scenario estate: `edge` holds **1** row of `kind='device'` and its
  weight is **0.0**, so `graph_snapshot`'s `min_edge_n` filter returns **zero** edges. A topology on
  the Overview would draw **two unconnected circles**. The class-level graph has 23 edges, but class
  co-occurrence is not network topology and labelling it as one would be the untrue chart this
  release exists to avoid.
- **Trade-off accepted**: an operator who wants topology takes one click. The link is in the
  estate map's own caption, where the question is asked.

## 318. The Overview's reading order, with severity first and two prose blocks gone (v0.16.7)

- **Decision** (decisions 4 and 6): **severity becomes band 1** and everything else moves down one.
  The order is: **(1) how bad is it** — active alarms by band; **(2) what is happening** —
  situations and alarms over time; **(3) where** — the estate map; **(4) which element is worst**;
  **(5) is the appliance keeping up**; **(6) what has it learned**.
- **What left, and what it answered**: the *"Your labelling"* block — a heading, a 24-word
  paragraph and two stat tiles — is **deleted from the Overview**. It answered *"how many situations
  can I judge"*, which the Labelling screen answers with the situations themselves in front of the
  operator; a counter on a different screen was a number with nowhere to act on it. The link stays,
  in the Operations group of the sidebar, where every other screen is reached. The *"Open
  situations"* list **stays**: it is not prose, it is the eight most recent situations with their
  ages, and it is the only place on this screen an operator can open one.
- **Reason**: *"how many critical alarms are active right now"* is the question that decides whether
  an operator gets out of their chair, and it was on no screen. It goes above everything that
  describes it.
- **Trade-off accepted**: an editor loses a count they had. They gain it back in one click, on the
  screen where the count is actionable.
- **Measured**, in Chromium against this release's own booted appliance holding 1 716 active alarms,
  v0.16.6 before: the Overview is **2 606 px at 390 px — 3.09 viewports** on an 844 px phone, with
  **8 charts, 4 stat tiles and 122 words of body prose** as admin (105 as editor, 74 as viewer), and
  **nothing above the fold counts an alarm**.

## 319. What v0.16.7 refuses, and what became drawable (v0.16.7)

- **Decision** (decision 8): four charts stay refused and one of v0.16.6's four **became partly
  drawable**; none of the four is drawn here.
- **Still refused, unchanged**: a **loss curve** (`challenger_run` holds no per-iteration trace —
  needs a table, so a pre-registration question first); a **residual distribution** (`0009`'s
  posture is no read of `shadow_opinion` below admin on any route, so it is a security decision
  before it is a chart); **per-fold results** (`evaluation_fold` stores membership, not results).
- **Newly named, still refused**: **severity over time** (#313) and **top elements over a window**
  — the latter is v0.16.6's fourth refusal and it is now exactly one route parameter away: `GROUP
  BY ne_id` over `alarm.first_seen` inside a window. It is not taken here because the same corpus
  measurement that refuses #313 refuses it: **1.14 seconds of alarm history**, so the window would
  be a control with one setting.
- **Measured**: the four v0.16.6 refusals were re-checked against the schema at `0016`, and three
  are unchanged. The fourth is blocked by data, not by schema.

## 320. The package tree does not move, and the measurement is the argument (v0.17.0)

- **Decision** (decision 1): `src/netcorenoc/`'s five layer directories and `engine/`'s six domains
  stay exactly as v0.15.1 left them. #207–#210 are **confirmed, not superseded**.
- **Reason**: the brief asks whether `engine/` *earns* 59 files, and the honest answer is measured
  rather than felt. The cross-domain import graph is a near-DAG: `correlate` is a pure sink
  (28 edges in, 0 out), `operate` and `report` are pure sources (20 and 14 out, 0 in), and the only
  cycle is `dataset ↔ model` at 1 and 2 edges. A folder whose six members form a DAG is six
  boundaries, not one drawer. `store/` is a data layer, not a second domain layer: 23 of its 26
  modules contain SQL and **zero** import `engine` or `api`.
- **Trade-off accepted**: the release spends none of its latitude on the package tree, so a reader
  who expected a redrawn `src/` gets the same tree with better guards. Part VIII decides it —
  *"ambiguity about whether a move is worth it resolves to the named cost. No cost, no move"* — and
  Part VII.7 forbids a rename whose only argument is taste.
- **Also decisive**: prime directive 3 pins the trap path's *contents* by hash, and all five of those
  modules import absolutely. Moving anything they name rewrites their import lines, which changes
  their bytes. So the interiors of `correlate/`, `dataset/`, `operate/` and `ingest/` are closed to
  this release by its own first constraint, and a restructure of `engine/` that skipped them would
  move only `model/`, `evaluation/` and `report/` — the three with no measured cost.
- **Measured**: 129 `.py` under `src/netcorenoc`; `engine/` 59 files / 13 326 lines in six domains;
  15 cross-domain edges, 1 cycle; `store/` 26 modules, 0 upward imports.

## 321. The 81 test files keep one flat directory, and the marker stays at one (v0.17.0)

- **Decision** (decision 2): no test directories, no new markers, no en-masse rename. A contributor
  adds `tests/test_<subject>.py` beside the rest, and `dom` remains the only marker.
- **Reason**: the cost of the flat layout was looked for and not found. What a newcomer actually
  needs is *"where is the fibre cut?"*, and `tests/` answers that by filename already —
  `test_correlate.py`, `test_receiver.py`, `test_scenarios.py`. Splitting into `unit/`,
  `integration/` and `ui/` would rewrite 57 of 81 paths that are named as text somewhere in this
  repository, against no defect anyone can point at. A restructure whose benefit is symmetry and
  whose cost is 57 rewritten references is the trade the maintainer refused.
- **Trade-off accepted**: `tests/test_ui_invariants.py` is 4 048 lines and the 400-line module guard
  covers `src/` and `ui/` but not `tests/`. That is a real gap and it is **F118**, not a move: a
  guard extended to test files would go red on 9 files today, which is a decision with an owner
  rather than something to bury in a restructure (directive 12).
- **Measured**: 81 `test_*.py`, 89 `.py`, 38 792 lines, one marker, 74 DOM tests executed; 57 of the
  81 named as text somewhere, but every one of those in prose, a citation or a `-k` selector, and
  none in a guard that would silently stop guarding.

## 322. `eval/` splits by *what a thing is for*, and `tools/` states who runs it (v0.17.0)

- **Decision** (decision 3): `eval/` keeps its name and its harness, and the generators move under
  `eval/generators/`; the corpus stays at `eval/corpus/`. `tools/evidence/` — six per-release scripts
  — moves to `tools/evidence/` unchanged, and `tools/` gains a README stating which of its scripts an
  operator runs and which a release runs.
- **Reason**: the measured cost is a loaded gun, not an aesthetic. `eval/corpus/` is the subject the
  frozen gate is a baseline *of*, and `eval/corpus_gen.py` **writes into it** — `make corpus`
  regenerates the corpus that `make eval` gates on, in the same directory, with no record. Putting
  the generators one level down does not by itself prevent that; #324's re-baseline log is what makes
  the re-cut auditable, and the directory split is what makes the two roles legible to a reader.
- **Trade-off accepted**: `eval/` still holds three kinds of thing (a gate, a DSL, a simulation
  package). Splitting it into three top-level directories was rejected because `tests/test_structure.py`
  pins the top-level tree and `eval/simulation/` is imported by `tests/test_simulation.py` and
  `test_operation.py` by bare module name through `known-local-folder` — a top-level move would
  rewrite that isort configuration for no measured defect.
- **Measured**: `eval/` 3 068 lines across 12 modules plus 10 corpus scenarios (3 159 events) and one
  baseline; `tools/` 2 113 lines across 10 scripts, 4 operator-facing and 6 release-facing.

## 323. `docs/` gains a reader's first page and keeps the process record where it is (v0.17.0)

- **Decision** (decision 4): `docs/README.md` becomes the reader's entry point and states, in its
  first lines, which files are documentation and which two are append-only process record.
  `DECISIONS.md` and `findings.md` do not move.
- **Reason**: measured, **51 % of `docs/` is process record** — `DECISIONS.md` 3 594 lines and
  `findings.md` 1 780 of 10 598 — and both sit at the same level as `install.md` and `operate.md`,
  so a newcomer opening `docs/` cannot tell the two registers apart. The cost is a reader who starts
  in a 3 594-line append-only log looking for how to install the thing.
- **Trade-off accepted**: moving them into `docs/record/` would be the tidier tree and is refused on
  one measurement: **98+ docstrings in `src/` cite ADR numbers** and `docs/adr/DECISIONS.md` is named
  as text in 20 files. The gain is alphabetical; the cost is every citation in the tree.
- **Measured**: 29 files, 10 598 lines, three subdirectories; `adr/` + `findings.md` = 5 374 lines.

## 324. A baseline that cannot be re-cut is a baseline that forbids a corpus (v0.17.0)

- **Decision** (decision 6): `make eval-baseline REASON="…"` re-cuts the frozen baseline. It
  **refuses to run without a reason**, checks that before the two-minute replay, and appends the
  digest it replaced beside the digest it wrote — plus every aggregate metric that moved — to
  `eval/baselines/REBASELINE-LOG.md`.
- **Reason**: `make eval`'s stdout hash has held at `c2e8a0ce…` since v0.7.0, which is exactly what a
  large refactor needs: *did this change correlation behaviour when I did not mean to?* It is not a
  reason the corpus may never grow, and before this release the only way to grow it was to overwrite
  `eval/baselines/v0.2.0.json` by hand — an edit no reviewer can distinguish from a behaviour change
  that was papered over. A mandatory reason and a recorded pair of digests turn that into a commit
  someone can argue with.
- **Trade-off accepted**: the log is prose, so it records *a* reason rather than a *true* one. The
  alternative — a machine-checkable justification — would have to know what a legitimate corpus
  change is, which is the judgement the log exists to surface rather than to replace.
- **Measured**: refused three ways (no `REASON`, whitespace `REASON`, no `--reason`); the refusal
  returns in 0.42 s because it precedes the replay, and `tests/test_rebaseline.py` pins that ordering
  by monkeypatching `run_all` to explode. The happy path recorded 8 moved metrics and both digests.
- **Note on the renderer**: the log writes values with `repr`, not the delta table's 4-decimal
  `_fmt`. The v0.2.0 baseline holds `pairwise_f1 = 0.999955` against a current `0.999958` — a real
  move that `_fmt` prints as `1.0000 -> 1.0000`, which would have listed a metric as changed on a
  line showing two identical numbers.

## 325. What the corpus is a baseline of, and what the behaviour record cannot see (v0.17.0)

- **Decision** (decision 7): the corpus is a baseline of **grouping decisions on ten scenarios**, and
  nothing else. It is not a baseline of scoring arithmetic, not a sample of any customer's network,
  and not evidence for a promotion. The behaviour record's blind spots are declared in
  `behaviour_identity.py`'s own header, where the next release reads the instrument, and the one that
  is mechanically checkable is now checked.
- **Reason**: both instruments were measured rather than trusted, and both are narrower than their
  reputation. The eval gate collapses correctly when a grouping decision changes — forcing
  `linked=False` moves the hash to `bb890b78…` and prints two gated regressions — but **halving the
  class-affinity term moved no aggregate metric at all**, because no link on this corpus crossed the
  threshold differently. The record, meanwhile, drives **nine query parameters across four routes
  with no query string**, `q` — the v0.16.1 server-side search — among them.
- **Trade-off accepted**: the query-parameter gap is declared rather than closed. Driving them would
  change the record, which directive 2 forbids this release; declaring them makes the next release's
  choice explicit instead of accidental.
- **Measured**: 10 scenarios, 3 159 events, 20 distinct varbind OIDs, none a severity field. Gate
  sensitivity: `linked=False` → red; `term_a × 0.5` → identical; corpus directory moved → identical
  at `c2e8a0ce…`; one scenario added → `28b77470…`. Record: module rename with import-only rewrites →
  identical at `acd2763b…`; one added response key → `f0dbd63d…`; one route docstring edited → moved
  by four `/openapi.json` lines.

## 326. `SUBMODULES` is derived, because the rule was right and the list was 66 % of the tree (v0.17.0)

- **Decision** (directive 11): `tests/test_structure.py`'s `SUBMODULES` — a hand-written list of 84
  dotted names — becomes `sorted(_source_modules())`, read off `src/netcorenoc` by `rglob`. The
  `api.` and `store.` package-shape tests keep their assertions and read the same walk through
  `_package_modules()`.
- **Reason**: the rule has been unchanged since v0.5.0 — *every runtime submodule must resolve from
  the installed package under its unchanged name*, which is what keeps the F12 class of defect (a
  source tree the tests pass against and a wheel would not reproduce) impossible. The list had
  fallen to **84 of 128**: 44 modules were never imported by any test, including **every module of
  `engine/dataset/`, `engine/model/`, `engine/evaluation/` and `engine/report/`** — four of
  `engine/`'s six domains, `engine.dataset.capture` on the trap path among them — plus
  `crosscutting/administration`, `engine/operate/resources`, `api/routes` and `__main__`.
- **The cost, named**: an unimportable module in any of those four domains was a green build. The
  guard's own subject could be edited away, which is the hole
  `test_no_module_may_join_the_allowlist` closes for the size guard and nothing closed here. This is
  F112 and F113's shape — *the rule was right and the file list was one entry long* — at 34 entries.
- **Trade-off accepted**: a derived set cannot express *"this module is deliberately not importable"*.
  Nothing in the tree wants to: all 128 import cleanly, measured. If one ever must not, the
  exemption becomes a named constant with a reason, which is the visible diff `DEBT_ALLOWLIST` is.
- **Why `api.` and `store.` kept their own tests**: they were the only two packages whose contents
  were compared against disk in both directions, and that property is worth keeping stated. The
  difference is that they compared a hand-written *slice* against disk, and every layer is now
  covered by construction rather than three of five being covered by someone remembering.
- **Measured**: `test_every_submodule_resolves` went from **84 parametrized cases to 128**, 40 of
  them in the four previously unguarded `engine/` domains. Four new guard-the-guard tests: the walk
  finds ≥ 120 names, every layer directory and every `engine/` domain contributes at least one, a
  package `__init__` is named by its package, and the module and package views agree with the
  filesystem. Injection: `rglob` narrowed to `glob` → red, naming the domains it lost.

## 327. The corpus is pinned by digest, because the eval hash is not sensitive to it (v0.17.0)

- **Decision** (decision 7): `tests/test_eval.py` pins `eval/corpus/` by a path-and-contents digest
  with the scenario count and the total event count beside it. A release that grows the corpus updates
  all three in the same commit, next to the `make eval-baseline REASON="…"` entry that re-cuts the
  baseline (#324).
- **Reason**: `make corpus` regenerates the corpus and `make eval` gates on it, and **nothing
  compared the two**. A regeneration that changed a scenario re-measured the frozen baseline against
  a different subject, and the only symptom was a `make eval` hash that moved for a reason nobody had
  to state. The pin turns that into a red test naming which of the three things changed.
- **What makes it worth having rather than redundant**: measured in Phase 0, `make eval`'s stdout
  hash is **insensitive to a 50 % perturbation of the class-affinity term** — no link on this corpus
  crossed the threshold differently, so no aggregate metric moved. A snapshot of aggregates can only
  see a change that moves an aggregate. A digest over the corpus bytes is insensitive to nothing, and
  the two instruments now fail for different reasons, which is the point of having both.
- **Why the path is in the digest**: `harness.run_all` enumerates the directory with
  `sorted(CORPUS_DIR.glob("*.json"))`, so the **filenames are the replay order**. A digest over
  contents alone would let two scenarios swap names and change the order silently.
- **Trade-off accepted**: three constants to update whenever the corpus legitimately changes. That is
  the reviewable-line-in-a-diff cost `TRAP_PATH_HASHES`, `UI_HASHES` and `SRC_TREE_DIGEST` already
  pay, and the alternative is the invisible edit above.
- **Measured**: 10 scenarios, 3 159 events, digest `85f73f07…`. Injections: one varbind value changed
  inside a scenario, count preserved → red on the digest; a scenario file renamed with bytes
  identical → red on the digest; a scenario added → red on the count. Control green each time.

## 328. Superseding #322 — the `eval/` move is withdrawn, because it removes no cost (v0.17.0)

- **Decision**: **#322 is superseded.** `eval/corpus_gen.py` and `eval/background_gen.py` stay where
  they are; no `eval/generators/` directory is created. `tools/` is unchanged. #322's reading of what
  `eval/` holds stands; its proposed move does not.
- **Reason**: #322 named the cost as *"the generators write into the corpus the frozen gate is a
  baseline of, in the same directory, with no record"* — and then proposed a directory as the remedy.
  Writing it out made the flaw plain: **moving a generator one level down prevents nothing.**
  `make corpus` would still rewrite `eval/corpus/`, the gate would still be re-measured against a
  changed subject, and the only difference would be the path in the traceback. That is precisely the
  rename Part VII.7 forbids — *no rename whose only argument is taste* — and Part VIII decides it:
  ambiguity about whether a move is worth it resolves to the named cost, and this move's named cost
  survives the move.
- **What replaced it**: #327's corpus digest, which removes the actual cost. The silent regeneration
  is now a red test that names whether the count, the event total or a scenario's bytes moved.
- **Trade-off accepted**: `eval/` still holds four kinds of thing under one name — a gate (harness,
  metrics, baselines), a DSL, two generators and a simulation package — and a reader still has to
  learn that. The honest ranking is that the legibility complaint is real and small, and the
  correctness complaint was the one worth a commit. `eval/README.md` states the four roles, which is
  what the directory split would have communicated at none of its cost.
- **Measured**: the move would have touched `Makefile`, `pyproject.toml`'s `known-local-folder`,
  `tests/test_scoring.py`'s module denylist and five prose references, and changed no guard's verdict
  on any input. Neither generator is imported by anything — both are scripts — so the move had no
  import graph to simplify either.

## 329. The testbed scenario format extends the corpus shape and cannot carry truth (v0.17.0)

- **Decision** (decision 9): a new format in `testbed/scenarios/*.json`, reusing the corpus's event
  shape (`source`/`trap_oid`/`varbinds`) and adding three things: `hosts` (named NEs with an address,
  an IANA PEN and the ONUs behind them), `phases` instead of one flat timeline, and `per_onu` fan-out.
  The loader **refuses a `truth` key at any depth**.
- **Reason**: the existing DSL (`eval/scenario_dsl.py`) and the corpus JSON each answer a different
  question — a declarative simulator for `tests/test_operation.py`, and a *labelled* gate input. The
  lab needs neither: it needs a timeline an operator can interrupt, which is what `phases` are, and it
  must never produce a label, which is what the refusal is. Extending the corpus shape rather than the
  DSL keeps `trap_replay.encode_trap` as the one PDU encoder in the repository.
- **What replacing the DSL would have cost**: `eval/scenario_dsl.py` is driven by two test modules and
  `make sim`; folding the lab into it would have put an operator-triggered phase machine inside a
  module whose callers want a deterministic offline replay, and coupled the lab's evolution to a gate.
- **Why the refusal is stronger than a check**: making truth *unrepresentable* beats checking that it
  does not leak. The walk is recursive because `eval/corpus/*.json` keeps `truth` **inside each
  event**, so a top-level check would accept a fully labelled corpus file copied into the lab.
- **Trade-off accepted**: two scenario formats now exist in the repository. That is the honest cost of
  the boundary — one format that could carry truth and be pointed at a live appliance is the thing
  `PREREGISTRATION-0.10.0.md` §6 forbids.
- **Measured**: `pon_fiber_cut.json` resolves to 19 cut events over two hosts and 12 repair events;
  two loads are identical; `scenario.load(eval/corpus/fiber_cut.json)` raises verbatim.

## 330. The lab's live state is a file, and it carries a sequence number (v0.17.0)

- **Decision** (decision 10): `testbed/state/phase` holds one word and `testbed/state/phase.seq` a
  counter. `python testbed/control.py cut` writes both atomically; the agents poll them.
- **Reason**: the maintainer's ask is a gesture made while watching the console, so the phase is
  state rather than a script argument. The agents are separate processes — separate containers under
  compose — and need to see a transition within a second of each other. A file on a shared volume does
  that with no port, no protocol and **no new runtime dependency** (directive 6), and it is the thing
  an operator can `cat` when the lab misbehaves.
- **Why the sequence number is not decoration**: without it an agent cannot distinguish *"still cut"*
  from *"cut again"*, and re-cutting is the fastest way to watch a situation form twice. A phase file
  alone makes the second cut invisible.
- **Trade-off accepted**: polling, at 0.25 s. A socket would be prompter and would add a protocol to
  debug; the lab's resolution is a human watching a browser, and 250 ms is under it.
- **Measured**: `cut` twice yields `(cut, 1)` then `(cut, 2)`; a corrupt `phase.seq` reads as `steady`
  rather than raising, so the lab's first second is not its most fragile.

## 331. One container per NE, measured against the alternative (v0.17.0)

- **Decision** (decision 11): one process — one container under compose — per simulated host.
- **Reason**: the maintainer's stated need is **two different hosts**, and `trap_replay.Sender` can
  already send from two source addresses in one process, so the cheap option was available and was
  rejected on three counts. One process means one crash takes both NEs down; one `--collector` flag
  points both at the same appliance, so "half the estate is pointed somewhere else" is untestable; and
  killing one NE — the most obvious thing to do in a lab — is not a thing you can do.
- **The measured cost of the choice**: two extra Python processes, about 30 MB resident, and a second
  `Dockerfile`. The NE image carries `pysnmp` and nothing else — **no new dependency**, since the
  appliance already requires it — and copies no `src/`, so directive 7 holds at the image layer too.
- **The failure this choice exposed, which is the real find**: `Sender.socket_for` binds its source
  under `contextlib.suppress(OSError)`, so an unbindable address **silently falls back to the default
  local address**. Correct for a load generator; fatal for a lab whose entire claim is two sources,
  because the console then shows one device and nothing says why. Each agent therefore binds its own
  address up front and exits non-zero if it cannot.
- **Measured**: `SELECT DISTINCT ip FROM device` after a run returns `127.0.0.2` and `127.0.0.3` —
  two rows, from the database rather than from a log line.

## 332. The evidence boundary the lab cannot cross, and where it is enforced (v0.17.0)

- **Decision** (decision 12): three guards, each demonstrated red. (a) `scenario.load` refuses ground
  truth, so generated traffic has no label to leak. (b) `tests/test_testbed.py` asserts over the AST
  that no module under `src/netcorenoc/` imports the lab. (c) `MANIFEST.in` prunes `testbed/` and
  `.dockerignore` excludes it, so it cannot ship.
- **Reason**: `PREREGISTRATION-0.10.0.md` §6 forbids the generator's truth from reaching the promotion
  path, and before this release that held because pointing a generator at a live appliance was awkward.
  v0.17.0 makes it one command, so the boundary has to move from circumstance into the tree.
- **Why the layer guard could not do (b)**: `test_layers.py::_imports` collects only `netcorenoc.*`
  names, so `from ne import control` inside `src/` would be **invisible** to it — the layer table has
  no row for a directory outside the package, and adding one would mean classifying the lab as a
  layer, which it is not. Hence a guard of its own, over the AST rather than over text.
- **Trade-off accepted**: (b) is a second import guard rather than an extension of the first. Two
  guards with clear scopes beat one guard whose scope has to be explained.
- **Measured**: injections — `from ne import control` added to `src/netcorenoc/main.py` → red, naming
  the file and line; the lab compose pointed at `netcorenoc-data` → red; pointed at `8080:8080` → red;
  `eval/corpus/fiber_cut.json` loaded as a testbed scenario → red. Control green after each.

## 333. The lab runs without Docker too, and that is the path v0.17.0 could execute (v0.17.0)

- **Decision**: `testbed/run_local.py` brings up the appliance and both agents on loopback aliases,
  and is a first-class entry point rather than a fallback. `make lab`, `make lab-demo`.
- **Reason**: two, and the second is the honest one. It is the faster loop — the console is static ES
  modules and the appliance is one process, so a lab needing an image rebuild to change a trap offset
  is a lab people stop using. And **it is the only path this release could run**: the build environment
  had a working Docker daemon and no reachable registry (`registry-1.docker.io` answers 403 to the
  egress proxy, an organisation policy denial), so no base image could be pulled and `docker compose
  up` was never executed.
- **What that means for the claims**: every measured number about the lab came from `run_local.py`.
  The compose file is written and `docker compose config` validates it; it is **not proven**, and
  `testbed/README.md` §"What was actually run" and the compose preamble both say so. Part VIII
  resolves an unrun testbed to *"it does not work"*, and the honest report is which half was run.
- **Trade-off accepted**: two entry points to keep working. They share the agent, the scenario loader
  and the control file — only the address source and the collector host differ, which is why `--address`
  exists.
- **Measured**: `/healthz` in **1.0 s** from a clean state; three cut/repair cycles in **112 s**;
  25 of 25 alarms cleared; one situation of 24 members named `Storm -> 127.0.0.2 and 1 more`.

## 334. What the lab demonstrates that no gate could: the appliance learning a vendor's clears (v0.17.0)

- **Decision**: the scenario uses the **standard** `linkDown`/`linkUp` pair for the span and a
  **vendor** arc for the ONUs, deliberately, so one clears immediately and the other has to be learned.
- **Reason**: the span pair is in `known_oids.CLEAR_PAIR_SEEDS` (RFC 3418 / RFC 2863), so it clears on
  the first repair with nothing configured. The ONU pair is not bundled, and
  `learn.CLEAR_CYCLES_TO_LEARN = 2` means two full alternations before it is trusted — so cut and
  repair three times and the ONU alarms start clearing too. That progression *is* the product's thesis,
  and it is not visible in `make eval`, which replays each scenario once against a frozen baseline.
- **What it also fixes**: #314 recorded that **no shipped corpus scenario closes anything**, which is
  why severity is unknowable on the corpus. The lab closes 25 alarms per run. That does not make
  severity placeable — `SEVERITY_MIN_CLOSED = 50` is per NE and the lab is nowhere near it, and
  v0.17.0 deliberately does not lower it — but it is the first thing in this repository that generates
  alarm lifetimes at all, which is what v0.17.2's corpus work needs.
- **Trade-off accepted**: the first two cut/repair cycles leave ONU alarms active, which reads as a
  bug to someone who has not read the README. Stated there, in the table and in the scenario's own
  `notes`, because the alternative is a lab that fakes zero-configuration by configuring it.
- **Measured**: after three cycles, `edge` holds three `clear_pair` rows —
  `1.3.6.1.6.3.1.1.5.3 → …5.4` (bundled), `2011.6.128.1.1.2.2 → …2.4` and `1271.2.1.2 → …2.1.3`
  (both learned) — and every alarm is `cleared`, every situation `resolved`.

## 335. What CI must run, and the four things it never did (v0.17.0)

- **Decision** (decision 13): one job becomes **four parallel jobs** — `static`, `tests`, `console`,
  `appliance`. In: the DOM tests on a runner with Node, the coverage number reported rather than only
  gated, the wheel built and booted, the container image built, and the testbed driven end to end. Out:
  a second OS and a second Python version.
- **Reason, per missing thing, measured against the tree at v0.16.7**:
  * **the 74 DOM tests never ran.** They are ordinary pytest tests so `make test` *collected* them and
    **skipped** them, because the runner had no Node — and a skip is not a failure. Ten consecutive
    releases shipped a console defect only a browser found. The new job asserts the count is non-zero
    and fails on the word `skipped`, so the exact state CI was in for five releases is now red.
  * **coverage was measured and discarded.** `fail_under = 85` means a slide from 95.52 % to 86 % was
    legal and invisible. Printed into the job summary now.
  * **the image was never built.** F85 shipped a wheel whose console was missing five modules; the
    only thing that catches that class is building the artifact and asking it for a page.
  * **the appliance was never started.** Every gate ran against a source tree. Nothing proved the
    thing boots, applies sixteen migrations and answers `/healthz`.
- **Why parallel**: the old job ran its steps in sequence, so a formatting error hid every test result
  behind it. Four jobs cost the same runner minutes and give four independent answers.
- **Why no second OS or Python**: the appliance is one asyncio process on SQLite with five
  dependencies, and `requires-python = ">=3.12"`. A matrix would quadruple the wait for a second
  answer nobody has a use for yet. That is a deliberate omission, not an oversight.
- **Why `actions/setup-node` is NOT used**: `tests/test_workflows.py` requires every action pinned by a
  40-character commit SHA, and the environment this release was built in cannot reach
  `github.com/actions/*` — so pinning one would mean committing a SHA nobody here verified, and a wrong
  pin fails with an error pointing at nothing. `ubuntu-latest` ships Node in its toolcache, so the
  ordinary case needs no action; a step checks the version and **fails with the remedy in its message**
  if the image ever drops below the harness's floor of 22.
- **Trade-off accepted**: the `appliance` job's `make dist-image` step could not be exercised here (no
  reachable registry), so it is the one step in this workflow that v0.17.0 did not run. Named in the
  handoff rather than left to be discovered.
- **Measured**: every other step's logic was executed locally against both a good and a broken input.
  DOM skip-detection: green output → pass; `74 skipped` → fail; `no tests ran` → fail; `0 passed` →
  fail. Testbed assertions: the real lab database → pass; one device row deleted → fail naming the
  sources; every alarm forced `active` → fail; membership cut to 4 → fail; `clear_pair` rows deleted →
  fail. Wheel boot: installed into a clean venv, `/healthz` returned
  `{"status":"ok","version":"0.16.7"}`, five console paths returned 200 including
  `.well-known/security.txt`, `PRAGMA user_version` = 16.

## 336. Renumbering the v0.17 block, because the table disagreed with the release again (v0.17.0)

- **Decision**: `docs/plans/releases.md` gains two rows and moves one. **v0.17.0 is the foundations**
  (this release); **v0.17.1** the standard alarm vocabulary and vendor severity defaults; **v0.17.2**
  the corpus, F76 and the correlation window; **v0.17.3** the external cartridge, moved one place.
  v0.18.0 (archetypes) is unchanged. Twenty-five rows.
- **Reason**: the table said v0.17.0 was *the external cartridge* and the release that governs it is
  *the foundations*. That is the same defect #202, #249, #304 and #311 each caught one release later —
  **a table that disagrees with the release it governs** — and `test_documentation.py` caught it here
  before the number shipped, which is what it is for.
- **Why the foundations go first rather than anywhere else in the block**: the other three depend on
  machinery this release builds. v0.17.2 cannot grow the corpus without a baseline that can be re-cut
  with a recorded reason (#324). v0.17.1 reads a severity varbind that no scenario format could carry
  until now. And #314's blocker for severity was that **nothing in this repository closes an alarm** —
  the lab closes 25 per run. Shipping the cartridge first would have put this project's riskiest step
  on top of a gate nobody could re-cut.
- **Trade-off accepted**: the cartridge slips a fourth time (#184, #202, #249, now this). Its own brief
  already argues it should, and nothing in its argument moves — only its position.
- **Measured**: the table parses to 25 rows; every row has a `<!-- release-claim -->` marker and the
  guard confirms each agrees with the table; three stale in-document references to "v0.17.0's corpus
  work" and "whether v0.17.0 happens at all" were corrected in the same commit, and
  `docs/plans/cartridge.md`'s own claim marker moved to v0.17.3 — which the claim guard caught rather
  than a reader.

## 337. The standard read is value-driven, because the OID registries are unreachable (v0.17.1)

- **Decision** (decision 2): a severity is read from the trap's **own varbind values** when a value
  is a member of the X.733 perceived-severity vocabulary the repository already ships, with
  provenance `standard`. **No bundled OID table is used to find the field**, and none is shipped.
- **Reason**: the intended design was to key on the registered column — RFC 3877's ALARM-MIB and the
  IANA-ITU-ALARM-TC probable-cause registry. **Both sources are unreachable from this build
  environment**: `www.iana.org` and `www.rfc-editor.org` both answer **403** to the egress proxy, the
  same organisation policy denial that blocked the container registry in v0.17.0. Shipping OIDs
  recalled from memory and presenting them as registry-verified is exactly the fabrication this
  release exists to forbid (Part VIII: *if you cannot cite it, it is not placed*).
- **What the value-driven read rests on instead, and why it is stronger**: it makes **no assertion
  about any vendor**. The device transmitted the word `critical`; X.733 is the standard that defines
  that word as a perceived severity; the appliance believes the device. That is reading what the trap
  says, not asserting what a product does — and it works at whatever OID a vendor chose, which is the
  common real-world case an OID table would miss.
- **Trade-off accepted**: a varbind whose value happens to be a severity word for another reason —
  a `minor` that means a version qualifier — is read as a severity. The cost is bounded: the
  provenance says `standard`, the screen shows it, and `declared` outranks it, so an operator can
  overrule it in one gesture. The alternative is the status quo, which places nothing at all.
- **Measured**: 9 307 corpus varbind instances scanned; **2 338 carry an X.733 token as their value**,
  across four vendor arcs (Huawei `2011.6.128.1.1.2.44`, Axis `368.1.1.9`, Cisco `9.9.276.1.1.4`).
  The lab's traps carry 12. Both registry hosts: `connect_rejected … 403` at the proxy.

## 338. Precedence: declared > standard > learned > vendor (v0.17.1)

- **Decision** (decision 1): an operator's declaration wins; then the severity the trap itself
  carried; then what the learner confirmed from this deployment; then a bundled vendor default.
- **Reason**: the ordering follows **how specific the evidence is to this alarm**. A declaration is
  this operator's instruction about their own network. A standard-vocabulary value is what the
  equipment said **about this alarm instance**, in a vocabulary the ITU defined — not an inference at
  all. A learned severity is inferred, but from *this* deployment's own stream. A vendor default is
  attested yet generic: it describes a product, not an instance and not a network.
- **What the losing order costs**: `declared > standard > vendor > learned` puts a vendor's
  publication above a measurement taken on the operator's own equipment. Its argument is that an
  attested fact beats a statistical inference — fair in the abstract, and weaker here because the
  learner's bar is high (`confirm_ordinality` needs monotonic median lifetimes across values), so a
  learned severity that exists at all has cleared more evidence than a table row ever will.
- **Trade-off accepted**: a vendor default that is right and a learned severity that is wrong will
  resolve to the wrong one. The operator's declaration is the recourse, and it is already built.
- **Measured**: the `vendor` arm is **specified and unpopulated** — see #339. The chain therefore
  resolves `declared > standard > learned` today, and adding vendor rows later changes no code.

## 339. The vendor table is refused for this release, with the reason (v0.17.1)

- **Decision** (decisions 3 and 7): **no vendor rows ship.** V.3 is refused, not deferred quietly.
  `known_oids.py` gains no OID table and no data file.
- **Reason**: IV.2 requires a URL or document identifier **a reader can check**, and Part VIII
  resolves an unverifiable row to leaving it out. Every vendor row would have rested on an OID I
  could not verify against any reachable source, dressed in a citation I could not open. A table of
  plausible-looking OIDs with real-looking references is worse than no table: it is the exact failure
  — *a severity asserted on a vendor's behalf* — that prime directive 1 forbids, wearing the costume
  of the fix.
- **Trade-off accepted**: the maintainer's example (*Huawei publishes trap X as GRAVE / Remote Fail*)
  is **not** delivered. What is delivered instead covers the case that example is drawn from, by a
  different route: Huawei's own traps in the shipped corpus carry `critical`/`major`/`minor` as
  values, and those are now read. The vendor table would add the case where a vendor publishes a
  severity the trap does **not** carry — which is the part that genuinely needs the citation.
- **What a later release needs**: reachable `www.iana.org` and `www.rfc-editor.org`, or the registry
  text supplied into the repository by the maintainer. Then the rows are mechanical.
- **Measured**: both hosts 403 at the egress proxy, recorded in the proxy's own failure log.

## 340. The standard read resolves at READ time, not at ingest (v0.17.1)

- **Decision**: the standard severity is computed from `alarm.varbinds` when an alarm is read, in
  `store/read_models.py`, beside the declaration lookup. **`engine.py::_resolve_severity` is not
  touched**, `alarm.severity` keeps meaning *learned*, and no migration is added.
- **Reason**: v0.16.7 already decided this shape for the operator's declaration (#315: *a declaration
  does not fill `alarm.severity`, and the census resolves it at read time*). The standard read is the
  same kind of thing — a resolution over evidence already stored — so it belongs in the same place.
  Three things fall out for free: the **trap path's file contents are unchanged** (prime directive 5),
  there is **no per-packet cost** (Part I.3), and `make eval` cannot move, because nothing at ingest
  changes.
- **Trade-off accepted**: the resolution runs per read rather than once per trap. It is a dictionary
  lookup over varbinds already parsed into JSON on the row, and the census already parses them for
  `closed_alarm_varbind_lifetimes`; the read path was already doing this work for the declaration.
- **Measured**: `engine.py` SHA `85cff6b1…` unchanged; `make eval` byte-identical at `c2e8a0ce…`;
  no migration, `user_version` stays 16.

## 341. Provenance is a first-class field, and `vendor_scaled` is not reused (v0.17.1)

- **Decision** (decision 4): `severity_census` gains a `provenance` breakdown naming
  `declared`, `standard` and `learned` separately, and the wire keeps carrying **ranks**, with
  `format.js` owning every displayed name (#312). `vendor_scaled` is untouched.
- **Reason**: `vendor_scaled` already means *a rank above `VOCAB_MAX_RANK` from a vendor's own
  numbering* (F99). Overloading it to mean *"placed from a vendor table"* would give one key two
  meanings across two releases, which is how two surfaces come to disagree about the same alarm —
  the exact failure #312's rank-not-name rule exists to prevent.
- **Trade-off accepted**: the census payload grows. It is aggregate counts, not rows.
- **Measured**: before this release, `severity` on `/api/stats` read
  `{active: 12, placed: {}, unplaced: 12, vendor_scaled: 0, declared: 0}` on a 14-cycle lab.

## 342. F123 is recorded and NOT fixed here (v0.17.1)

- **Decision**: the entity discriminator promoting the ITU perceived-severity column is **F123**,
  recorded with its evidence and left unfixed.
- **Reason**: the fix is one entry in `varbind_profile._SKIP_OIDS` — a list whose comment already
  reads *"standard framing varbinds are never entity discriminators"*, so the mechanism is present
  and the defect is that this field is not in it. But keying the skip on an OID needs the OID I
  cannot cite (#337), and keying it on the **value vocabulary** disqualifies varbinds in the shipped
  corpus: **2 338 corpus varbind instances carry X.733 tokens**, so entity inference on the corpus
  would move and `make eval` with it. That breaks prime directive 5 in a release whose whole claim is
  that the gate did not move.
- **Trade-off accepted**: the lab keeps inventing entities named `critical`, `major` and `minor`, and
  keeps collapsing six ONUs into one alarm row. That is severe and it is in the finding, at the top.
- **What a later release needs**: a pre-registration, because it changes entity inference and
  therefore what the promotion metrics are computed against (Appendix C, (c)).
- **Measured**: entity rows 3-6 on NE 1 have `key_source = 1.3.6.1.2.1.118.1.2.2.1.4` and keys
  `cleared`, `critical`, `major`, `minor`. The alarm row with id 28 shows `instance='major'`, `count=6` — six
  distinct ONUs in one row.

## 343. Renaming an alarm class is refused, and named as its own feature (v0.17.1)

- **Decision** (decision 6): the maintainer's *"renomear"* is **not** built here. The operator can
  already re-grade (`POST /api/labels` with `kind='severity'`) and this release makes that
  declaration outrank the new standard read. A display **name** for an alarm class is a different
  object and gets its own plan entry.
- **Reason**: a severity is an ordinal drawn from a fixed six-token vocabulary; a name is free text
  belonging to an alarm class, which raises questions this release has measured nothing about —
  whether it is scoped, whether it appears in the audit trail, whether it collides with
  `situation.operator_name`, and what it does to search. Half-building it is what Part VII.5 forbids.
- **Trade-off accepted**: the maintainer asked for three verbs — rename, re-grade, override — and
  this release delivers two. Stated plainly rather than implied by silence.
- **Measured**: `POST /api/labels` already accepts `kind='severity'` and v0.16.3's route is
  unchanged; `alarm_class` has no name column and `0016` adds none.

## 344. Every bundled table cites its source, and a derived guard enforces it (v0.17.1)

- **Decision**: `ingest/known_oids.py` gains **one** `BUNDLED_SOURCES` mapping, keyed by table name,
  naming the standard or registry behind every public-data table it ships. `tests/test_known_oids.py`
  **derives the set of tables from the module** and asserts each has a non-empty entry — and that the
  mapping cites nothing that is not a table.
- **Reason**: #337 closes the dishonesty for `SEVERITY_VOCAB`. Written as a list of the tables anyone
  was thinking about, the guard would have covered exactly that one. Derived, its first run named
  four more — `IANA_ENTERPRISES`, `STANDARD_TRAPS`, `WELL_KNOWN_VARBINDS` and `CLEAR_PAIR_SEEDS` —
  all shipping public data with the citation in a comment or nowhere. This is the repository's
  recurring defect class (F92, F98, F112, F113, F114, F121) caught before it shipped, not after.
- **Why a constant and not a comment**: a comment cannot be shown to an operator asking which
  standard a `standard` severity came from, and no guard can read one. The release's rule is *name
  the source*, and a source the appliance cannot quote is not one.
- **Why one mapping and not five constants**: the first shape was `<NAME>_SOURCE` per table. That is
  five names in the module, five lines in `vulture_allowlist.py`, and a sixth of each to remember
  when v0.18.0 adds a table — the same growing hand-written list the guard exists to replace. Folded
  into one mapping it is **one** allowlist line, fixed, and adding a table requires no edit to any
  list: the guard simply fails until its citation is written.
- **Trade-off accepted**: `STANDARD_TRAPS`' citation names four documents for six OIDs, which is
  verbose. Citing them as "RFC 3418" would have been one line and wrong about three of the six:
  linkDown/linkUp are RFC 2863's and egpNeighborLoss is RFC 1213's, sharing the subtree but not the
  defining document.
- **Not re-verified**: `IANA_ENTERPRISES`' citation says in its own text that the rows were not
  checked against the registry for this release — `www.iana.org` answers 403 to this build
  environment's egress proxy. The citation says where a reader checks; it does not claim anyone here
  did.
- **Nothing in `src/` reads it yet.** The console's source line is the reader it is for (V.4), so it
  carries one `vulture_allowlist.py` entry until then, with that stated in the entry.
- **Demonstrated red**: a bundled `PON_ONU_STATES` table added with no citation fails the guard by
  name.

## 345. The lab raises one alarm that carries no severity at all (v0.17.1)

- **Decision**: `testbed/scenarios/pon_fiber_cut.json` gains a cut-phase rectifier fault
  (`1.3.6.1.4.1.2011.6.128.1.1.4.7`) whose varbinds are an identifier and a sentence of English —
  no severity column — and which has **no clear in the repair phase**, so it is still active when
  the demo settles.
- **Reason**: measured after #337 went in, the lab read `placed {0: 2, 1: 9, 2: 1}` and
  **`unplaced 0`**, because every event in the scenario carried the ALARM-MIB column. That number is
  true and it is about a corpus chosen to make it true. A lab that places everything demonstrates
  half the census and hides the half prime directive 2 is about: the appliance's willingness to say
  it does not know. The console's `—` had nothing to render.
- **Why it never clears**: an unplaced alarm that disappears on repair is not there when an operator
  looks. It is also the realistic case — a subsystem that never implemented ALARM-MIB does not start
  reporting severity because the fibre was fixed.
- **Trade-off accepted**: `make lab-demo` now settles with one permanently active alarm. That is a
  true statement about the modelled estate, and the scenario's `role` and `notes` both say so.
- **What it is for**: it is the alarm an operator **declares** a severity on. That gesture is the
  only evidence in the building (`PREREGISTRATION-0.10.0.md` §6), and the lab now has somewhere to
  make it.
- **Measured**: cut phase 5 events -> 6; one carries no severity column; `repair` still clears the
  span on the first cycle and the ONUs from the third.

## 346. The ALARM-MIB column number is used and not named (v0.17.1)

- **Decision**: `1.3.6.1.2.1.118.1.2.2.1.4` is described everywhere as *the arc the lab's NEs emit*
  and **never** as a named `alarmActiveEntry` column.
- **Reason**: RFC 3877 is unreachable from this build environment (`www.rfc-editor.org` answers 403
  to the egress proxy), so which column `.4` is cannot be checked here. A draft of
  `tests/test_known_oids.py` called it `alarmActiveResourceId`; counting the columns in the RFC's
  table from memory puts `.4` elsewhere, and a citation that is probably wrong is worse than none —
  it is exactly the defect #337 exists to close, committed in the commit that closes it.
- **Why it costs nothing**: `standard_severity` is keyed on the **value**, not the OID (#337). The
  OID it returns is a pointer for the operator — *this is the varbind to look at on your device* —
  not a claim about a registry. The read works at whatever OID the device chose and would be
  unaffected if the lab moved it.
- **Trade-off accepted**: the console can say which varbind carried the severity but not what that
  varbind is called. Naming it is one reachable RFC away and is a documentation change, not a code
  one.

## 347. No vendor MIB file, proved by what files contain and not by what they are called (v0.17.1)

- **Decision**: `tests/test_supply_chain.py::test_no_vendor_mib_file_is_in_this_repository` searches
  the **tracked tree** and fails on any file whose *contents* are an ASN.1 module defining SNMP
  objects — the ASN.1 module signature plus at least one SMIv2 macro, both required.
- **Reason**: #339 refuses vendor rows; this is the guarantee underneath it. Vendor MIBs carry the
  vendor's copyright even where the vendor publishes them, so the property that matters is legal and
  attaches to the file's *content*, not to its name. A guard keyed on `*.mib` and `*.my` passes on a
  MIB renamed `notes.md`, filed under `docs/reference/`, or given no extension — which is F51's shape
  and this repository's most repeated defect (F92, F98, F112, F113, F114, F121, F125).
- **Why both conditions**: the ASN.1 signature alone matches X.509 and LDAP schemas, which are ASN.1
  and are not what #339 is about. Requiring an SMIv2 macro as well is what makes it a *MIB*.
- **Why the guard cannot flag itself**: the signature it searches for is built by concatenation at
  import time, so it never appears literally in the test file. The alternative — excluding the guard
  by path — is a hole that a file only has to be moved through.
- **Guarded guard**: a second test builds a minimal SMIv2 module *written here* and asserts the
  detector recognises it, and a third asserts prose about MIBs (this repository is full of it) does
  not fire. Neutering the detector to always answer "no" leaves the main guard green and fails the
  second, which is the point of having it.
- **Demonstrated red**: a real Huawei-shaped MIB committed as `docs/reference/vendor-notes.md` — no
  MIB extension anywhere — fails the guard by name.
- **Scope**: the tracked tree, so it covers `testbed/`, `docs/` and `eval/corpus/` alike rather than
  the directories anyone thought to look in.

## 348. The console names the source of every placed severity, derived from the payload (v0.17.1)

- **Decision**: the Overview's severity band appends a provenance clause to its note —
  *"13 placed, 1 not placed — 13 read from the word the trap carried"* — and its source line names
  the whole precedence chain. `sourceLabel` turns a provenance key into an operator's phrase, and
  lives **in that panel**, not in `format.js`.
- **Reason**: *"13 placed"* is half an answer. An operator deciding whether to overrule a severity
  needs to know what they would be overruling — a word their own device transmitted, an inference
  this appliance drew across 200 observations, or a colleague's declaration. Those deserve different
  amounts of trust, and this release's rule is **name the source**: a severity that cannot say where
  it came from is not placed.
- **Why not in `format.js`**, which owns `band()` on the *"one place where a token becomes a name"*
  argument this would otherwise share: `band()` is read by four surfaces and this is read by one.
  A vocabulary with a single consumer belongs with its consumer and earns the move on the day a
  second surface needs it. It was written in `format.js` first, and the module-graph ceiling
  rejected it — that file had **228 bytes** of headroom (F127), so the alternative was a restructure
  of `format.js` in the commit that adds a feature. `format.js` is byte-identical in this release
  and the behaviour-identity record proves it.
- **Why the note and not a seventh bar**: provenance partitions the same alarms the bands already
  count. A row for it would be the same alarms drawn twice, and a reader adding the bars up would
  get twice the estate.
- **Derived from the payload, not listed**: the arms are whatever `provenance` holds, sorted by
  count, and `sourceLabel` falls back to the raw key for one this build does not know. A later
  release that adds a fourth source shows it without this file being edited — the fifth instance of
  F92's lesson in one panel, beside `SCALE`'s.
- **Zero arms are dropped**: *"0 learned"* on an estate with no learned severity is not the
  four-zeros defect — nobody reads it as a claim about alarms — and it is noise in a line that must
  stay readable at 390px.
- **`—` is unchanged.** v0.16.7's rule that an ungraded band renders `—` and never `0` is untouched
  and has its own test at both layers (F126 nearly re-introduced the defect from the other side).
- **Measured**, driven in Chromium against a live lab appliance, all three roles at 390/820/1440:
  zero horizontal overflow, zero console errors. The panel read *"13 placed, 1 not placed — 13 read
  from the word the trap carried"*; after one `POST /api/labels` as **editor** it read *"14 placed,
  0 not placed — 13 read from the word the trap carried, 1 from an operator's declaration"*. The
  same request as **viewer** is refused `403 insufficient role`.
- **Still visible and still not fixed here**: F116's *"1 alarms"* renders in the unplaced row. Its
  own disposition says the fix is one line in `chartdata.js` that moves every chart in the console,
  so it belongs in a commit with the pins that move with it — not in a release whose claim is that
  one route moved.

## 349. A class holds one raise/clear role for good (v0.18.0, F134)

- **The defect**: `ClearPairLearner.register` guarded only the orientation it was writing — *is
  this class already a raise? is that one already a clear?* — so an alternation beginning with the
  **clear** class registered the inverse of the shipped `linkDown → linkUp` seed. `_process`
  consults `clear_to_raise` before anything else, so every subsequent `linkDown` was dispatched to
  `_handle_clear` and no alarm was raised for that link again. Measured live: eight traps ending
  `linkDown`, **0 active alarms**.
- **The decision**: a class that already holds either role may not be given the other, ever. A pair
  is a statement about which of two classes turns an alarm ON and the appliance cannot hold both
  answers; registering the inverse does not add information, it **deletes an alarm**.
- **Why not resolve the contradiction instead**: on load, a stored pair present in both directions
  is **dropped**, not adjudicated. Picking a winner means guessing which of two contradictory rows
  was right, and guessing wrong reinstates the defect silently. Dropped means the two classes are
  ordinary alarms again — the raise is visible — until `CLEAR_PAIR_SEEDS` or two clean alternations
  re-establish the pair. An integrity warning says so.
- **The control**: `test_an_unrelated_pair_is_still_learned_after_one_is_known`. A guard that
  refused to learn anything would satisfy the fix and destroy the feature.

## 350. Learned cross-element affinity is withheld across enterprise subtrees (v0.18.0, F76)

- **The decision**: when two alarms are on different network elements *and* their trap OIDs are in
  different enterprise subtrees (the first seven dot-components), the `entity_affinity` term
  contributes 0. Same-element pairs are untouched — `E` is structural there, not learned — and
  class affinity is never withheld.
- **Why not a threshold, and why not a bridge count**: both were measured and neither works. The
  seven cross-incident links in `dual_incident` scored 0.5857 to 0.7243 against twenty-five
  within-incident links at 0.6161 to 0.7684 — **overlapping**, with one pair either side of the
  boundary at 0.7134 and 0.7131. And the two incidents were joined by **seven** edges, not the one
  weak bridge F76 describes, so no rule about how many links a merge needs would have separated
  them either. Measuring is what found this; the expected fix does not exist.
- **Why this is a prior and not a taxonomy**: `E` claims *"these two elements go together"*, and
  F61 measured that claim to cost six alarms. The subtree relation is independent evidence about
  whether the two alarms are the same kind of thing at all. Leaving class affinity ungated is what
  keeps *"structure emerges from the stream"* true across vendors: a pair that genuinely recurs
  accumulates `A` and links on it.
- **Why now**: `same_oid_root` was registered in `PREREGISTRATION-0.9.0.md` §2.3 in **v0.9.0** and
  went unimplemented for nine releases for one recorded reason — it needed an edit to
  `correlate.py`, whose bytes were pinned. The v0.18.0 brief withdrew that pin by name.
- **Measured, whole corpus**: `dual_incident` `pairwise_f1` 0.6364 → 1.0000, `ari` 0.0000 →
  1.0000, `over_merge_rate` 1.0000 → 0.0000. The other nine scenarios do not move on any metric;
  `under_merge_rate` stays 0.0000 on all ten; corpus `over_merge_rate` 0.0312 → 0.0000. Gating the
  class term as well was measured and changes nothing further, so the narrower gate ships.
- **Declared**: this is a correlation behaviour change. `make eval`'s stdout hash moves
  `c2e8a0ce…` → `c75b42aa…` (the intermediate `ecab6c45…`, before the baseline was re-cut, is recorded here because the printed table carries the baseline's own numbers, so the re-cut moves the hash a second time), the baseline is re-cut with its reason, and
  `tests/test_eval.py::DECLARED_DIVERGENCES` records `dual_incident` as a deliberate departure
  from the v0.2.0 parity baseline with a control asserting it is a real one.
- **The limitation**: no corpus scenario has a ground-truth incident spanning two subtrees on
  different elements, so the corpus cannot price this gate. The nearest measurement — thirty
  recurrences of one genuine cross-vendor pair yielding `entity_affinity 0.0000` and a total of
  0.4652 against a 0.5 threshold — says there is no such capability to lose today. The missing
  scenario is recorded as a gap, not argued away.

## 351. The champion is measured, and the measurement is not evidence (v0.18.0, Part II)

- **The gap**: the appliance could report on a challenger, on the feedback corpus and on the
  promotion gate, and could say nothing about the scorer that was running. No per-decision record,
  no score distribution, no count of links made and refused, no drift signal.
- **The decision**: `engine/correlate/monitor.py` counts the champion's own decisions as it makes
  them and `GET /api/correlation` serves them, lifetime and over the last 500 activations.
- **On screen it is one line, not a screen, and that is a correction.** This shipped first as a
  whole view in the Operations group. The maintainer's response is the decision: *"this
  correlation page is not necessary … the user doesn't want to know this information; they only
  want to know the result — whether the events are well correlated … it should be very compact,
  meaning these metrics only appear if the user clicks."* Situations already explains *this*
  grouping through `parts/why.js`; what was missing was whether the scorer producing it is
  currently deciding well. So the surface is one sentence above the situation list, with the
  detail not rendered at all until it is opened, and the whole view is deleted.
- **The verdict is derived and its rule is in the sentence it returns.** Two signals — the share
  of decisions within 0.05 of the threshold, and how far the recent accept rate has moved from
  the lifetime one — with loose bands, because this is a "look here" marker and not a gate.
- **In memory, never persisted**, and that is the honest shape rather than a shortcut: the caption
  can then say *"since this appliance started"* and mean it. A stored history would be a second
  thing to keep in step with the decisions it describes.
- **It is not evidence, structurally**: it writes nothing, reaches no promotion path, and the
  screen offers no control that records an opinion. Only a human gesture is evidence; measuring
  the champion is not labelling it.
- **Two horizons, because one number cannot answer *"is this normal?"***. The difference between
  them is the only drift signal that needs no stored history.
- **It earned its place immediately**: on four replayed scenarios, learned entity affinity carried
  **518 of 520** accepted links — F58's arithmetic, visible in the product for the first time.
- **Cost**: one call per activation, under the batch lock, over pairs the correlator already
  evaluated. `datagram_received` never reaches it, and
  `test_the_engine_holds_no_monitoring_logic` pays for the 21-line ceiling raise by asserting that
  every counter lives in the monitor.

## 352. The trap path's bytes are unpinned; its behaviour is asserted instead (v0.18.0)

- **What went**: `TRAP_PATH_HASHES`, `TRAP_PATH_BODY_HASHES`, their two tests and the shared
  import-stripping helper — 173 lines pinning five modules against v0.13.0.
- **What they were protecting**: the ingest path from being edited casually by a release with no
  business in it. Right while each release had a narrow theme it could be held to; the v0.18.0
  brief withdraws it in terms — *"its bytes are no longer frozen"*.
- **Why a hash was the wrong instrument anyway**: it could not distinguish a comment fix, an
  import reordering and a blocking `open()` on the per-packet path. All three were one event, and
  the remedy for all three was "recompute the hash" — which this file already says of
  `SRC_TREE_DIGEST` is how a pin absorbs whatever came with the change.
- **What replaces it**: a guard that reads `receiver.datagram_received`'s AST and fails on an
  `await`, an `async with`, a lock acquisition or an I/O call, plus
  `test_the_hot_path_guard_can_actually_fail`, which constructs each offence and requires it to be
  reported. This is not a new self-imposed rule: it is the one constraint the brief keeps, written
  as a test for the first time. *"Ingestion is sacred"* was a sentence in a document and a hash of
  a file, and no test anywhere checked that the path does not block.

## 353. Class affinity may not link two elements the appliance knows nothing about (v0.19.0)

- **The measurement**: 70 independent card failures, four vendors, one situation holding all 140
  alarms; 492 of its 650 links carried by class affinity, 580 of them between different devices.
  F138 has the numbers.
- **The rule**: when the two alarms are on different network elements **and** `E` is exactly zero,
  the class term is withheld. `E > 0` means the pair cleared `MIN_EDGE_N` — the appliance has
  watched those two elements together enough times to trust the edge — and from there class
  affinity applies in full.
- **Why this is not a rule against cross-element correlation**: it closes only where the appliance
  has learned *nothing at all* connecting the two elements, which is where it would otherwise be
  inferring a relationship between devices from the shape of their alarms. `docs/correlation.md`
  already claimed this behaviour — *"two alarms group only when they are on the same network
  element and within about 21 seconds"* — which was true at cold start and stopped being true the
  moment `A` learned anything. The doc described the first hour; this makes it describe every one.
- **What it cost**: nothing measurable. All ten corpus scenarios are byte-identical on every
  metric, before and after.
- **Why v0.18.0 did not do it**: it measured exactly this and found it changed nothing, on a
  corpus whose scenarios have two to four elements. The gate's cost and its benefit are both
  invisible below about a dozen elements, and `docs/plans/releases.md` had already recorded that
  the corpus contains no scenario able to price it. Running an estate priced it.

## 354. The console may register a fit this appliance made; it still may not assert a model (v0.19.0)

- **What changed**: `POST /api/models/register` turns a `challenger_run` the appliance itself
  fitted into a `model_version`. Until now the only way was the CLI.
- **The ground that kept it CLI-only**: *the thing that could put a new model in front of your
  traffic must not be reachable from the network.* That is honoured rather than set aside. **The
  body names a run id and nothing else** — no coefficients, no kind, no contract version — so a
  request cannot introduce a model this appliance did not fit. The parameters are read out of its
  own row. It is the construction `POST /api/promotion` already uses for its verdict, one table
  earlier, and `ModelRegisterIn` enforces it by *not having the fields* rather than by ignoring
  them.
- **What did not change**: promotion. Registering is not promoting, the judge still re-derives
  every floor, the power condition, the sealed holdout and the verdict, and an admin's click is
  the human gesture. The CLI path stays for a model fitted elsewhere, and that one is still not
  reachable from the network — which is the part of the posture doing the work.
- **Why it was worth doing**: the operator had no route from *"I have judged two hundred
  groupings"* to *"a model is deciding"* that did not require shell access to the appliance. A
  security posture that can only be satisfied by giving people a shell is not the posture anybody
  wanted.

## 355. The loss curve is recorded, so the screen that said it could not be drawn goes (v0.19.0)

- **What was there**: the Judge screen carried a heading reading *"Not drawn, because nothing
  measures it"* over a paragraph explaining that `challenger_run` keeps `iterations` as a count and
  no per-iteration trace. True, and an answer to the wrong question.
- **What replaced it**: `training.fit` records `log_loss` every `_TRACE_STRIDE` iterations plus a
  final point at the coefficients that were kept, migration `0017` stores it, and the Overview
  draws it. On a separable fixture the curve runs 0.693 — `ln 2`, the coin-flip baseline — down to
  0.061 over 21 points, monotonically.
- **The stride is why it is affordable**: `log_loss` is a second pass over every training row, so
  recording it each iteration would double a fit. `TRACE_POINTS` points regardless of
  `ITERATIONS` bounds the extra work, and the stride is arithmetic on two constants, so two runs
  still produce byte-identical coefficients **and** byte-identical traces. Determinism is the
  property this module is built around and a diagnostic does not get to spend it.
- **Old rows are `NULL`, not back-filled.** Those fits happened and nobody recorded their
  intermediate states; inventing a curve for them would be inventing the release's own evidence.

## 356. The evidence bars are counted live, behind a marker, not read off the last training run (v0.19.0)

- **The question**: *"I confirmed a grouping — did that do anything?"* The first cut read the
  counts off the newest `challenger_run`, which is written every `TRAIN_EVERY_TICKS` maintenance
  ticks — five minutes. An operator judged a grouping, looked at the bar, and saw it unmoved.
- **The second cut counted live** and cost 1.4 s per read under `store.lock`, which would have put
  a second and a half of ingestion stall behind every operator who opened the console.
- **What ships**: the census is computed by `corpus_stats` — the function `Shadow.train` calls,
  over the same rows, in the same order, so there is still exactly one implementation of the rule
  — and cached against a marker: the row count and highest id of the two tables a judgement
  writes. Two aggregate queries the planner answers from indexes. Measured: **1 410 ms** cold,
  **~3 ms** warm, and a fresh verdict moved `split_bags` from 5 to 6 on the very next read.
- **Not a TTL**, deliberately: a TTL makes the bar lag the click by exactly the interval chosen,
  which is the defect the card exists to disprove.

## 357. The value is the control: a declaration opens by clicking the thing it declares (v0.20.0)

- **The complaint**: *"instead of clicking on a specific action button, it would be more intuitive
  to simply click on the device to change its name. It would be easier to click on the severity
  level to change it, rather than clicking 'Edit severity' and then changing it."*
- **What was there**: three buttons — `Declare element`, `Declare class`, `Declare severity` — in
  one actions cell at the end of every member row, to edit three values that were already on the
  same row, one to four columns away. On a table that reaches 1 051 rows that is 3 153 buttons,
  none of them beside the thing it changes.
- **What ships**: `Declaration` takes a `face`, which is what goes **inside** its opener. The
  class, the title and the click stay in `declare.js`, so a control that opens this editor is the
  same control to every reader — the DOM harness still finds all three by `.declare-open`, and
  the worded opener is still the default for a caller with no value to click.
- **The affordance is at rest, not on hover.** Measured in Chromium at 1280 px: with the underline
  only on `:hover`, a column of device names is indistinguishable from the plain text it replaced,
  and an operator who never happens to hover never learns the value is editable. A faint dotted
  underline says so; hover makes it solid and takes the accent.
- **The actions cell keeps the hand-clear alone.** A hand-clear has no value to click: it asserts
  that an alarm which never cleared should be treated as cleared, which is not a property of
  anything on the row.

## 358. Restructure asks for a selection, then a destination — and the typed id is gone (v0.20.0)

- **The complaint**, and it is the sharpest in the brief: *"The most serious issue for me is the
  'Restructure this situation' section. It completely violates UI/UX principles. Users should be
  able to select alarms (with the 'Move' option appearing only after selection)... clicking 'Move'
  could immediately display open situations where the alarms could be moved — the same applies to
  'Merge'."*
- **What was there**: a heading, a paragraph, a confidence slider, **two number fields asking an
  operator to type a situation id from memory**, and three buttons, two of which were disabled
  with a tooltip explaining what to do first. The stylesheet had **no rule for any of it**.
- **The old defence, and why it no longer holds.** This module's header argued that *"the id is
  the identity — it is what an operator pastes into a chat during an incident"* and that *"a
  dropdown of every open situation is a search problem, which is v0.16.1's"*. The id is still the
  identity and the picker still shows it; what changed is that recalling it is no longer the
  operator's job. v0.16.1 shipped, and the filter in the picker is that search.
- **Split is not removed; it is where it belongs.** `operator_split` is *"move these to a situation
  that does not exist yet"*, so it is the first row of the same destination list rather than a
  third control asking a different question. The route and the evidence it writes are unchanged.
- **A multi-member move is several `/move` calls**, in order, reporting the first refusal. The
  route moves one alarm because what it asserts is about one alarm's membership, and the console
  does not invent a batch route to make its own layout tidier.

## 359. `Split (wrong grouping)` is renamed and not removed (v0.20.0)

- **The ask**: *"'Split (wrong grouping)' will likely never be used and should be removed."*
- **They are right about the word and it cannot be right about the gesture.** `split` is the name
  of the *route*; the question the operator is answering is whether the appliance got the grouping
  right. But `confirm` asserts every pair positive and `split` asserts the negatives, so a console
  that offered only the first would feed the correlator a corpus with no negative evidence in it —
  a worse defect than a badly-named button, and an invisible one.
- **What ships**: the button reads `Grouping is wrong`, beside `Confirm grouping`, which is the
  same question's two answers. The route, the payload and `PREREGISTRATION-0.16.0.md` §2's row are
  untouched.
- **The harness locates both verdicts by class** (`.verdict-confirm`, `.verdict-split`), because
  four scenarios found this button by the word `Split` and a rewording broke all four — a harness
  pinning wording it was never asserting.

## 360. The grouping section is one disclosure, and its closed state is the verdict (v0.20.0)

- **The complaint**: *"the correlation panel is not very intuitive... too much information; the
  user doesn't want to know all that — they want to know what to do right away"*, and separately
  that *"'Why these were grouped' should be hidden by default"*.
- **What was there**: a heading, three figures, a paragraph, three mean bars, and a **second**
  disclosure holding the per-link decomposition — all of it before the operator reached the
  decision, and the decomposition two presses from an expanded card.
- **What may not go behind the press**: the **verdict**. The band — computed from every link, not
  from a sample — is the one bit that changes what the operator does, so it is the toggle's own
  label, in a sentence, with the band's colour on the toggle's left edge exactly as on the panel
  it opens.
- **This is better for principle 2, not worse.** The per-term contributions are now **one** press
  away rather than two, and they are still complete when opened — no cap, which is how this screen
  stops carrying the product's central claim while still looking like it does (#245).

## 361. Three preferences, three cookies, and no first carve-out (v0.20.0)

- **What happened**: the Overview's time range was written against `localStorage` and
  `tests/test_security_ui.py` refused it, exactly as ADR #172 says an absolute should behave.
- **Why the guard is right**: the value of *"no `localStorage` anywhere"* is that it is an
  absolute. The first carve-out turns it into a judgement call on every future diff, and this one
  would have been made four years after the rule was written, by an author who had not read it.
- **What ships**: `ncn_range`, beside `ncn_theme` and `ncn_nav`, with the same threat model — a
  value outside the closed set is discarded, so a hostile cookie can at worst select a supported
  range. The **closed set is passed in** rather than restated in `theme.js`, because
  `views/parts/pulse.js` owns the list of durations and its own header says that two lists of
  durations is how they come to differ by one entry.


## 362. A window stores both instants and its IANA zone; a city label is never stored (v0.21.0)

- **D2 is "mandatory time zones", and the schema is where that becomes true.** `starts_at` and
  `ends_at` are epoch seconds — the same type every other instant in this database has — and `tz`
  is the canonical IANA name beside them. Neither replaces the other.
- **Why not instants alone**: a window declared as *"22:00 to 06:00, Brasília"* across a DST
  transition is **not** a fixed number of seconds. The wall clock is the operator's intent; the
  instants are what the check compares against. Keeping only the instants loses the intent, and
  `extend` on such a window would move the wrong edge.
- **Why not the label**: three of the cities the maintainer named — Washington, Brasília, Beijing —
  have **no zone of their own** (`America/Washington`, `America/Brasilia` and `Asia/Beijing` are
  all invalid against this build's own `zoneinfo`). Storing the label would store something
  `ZoneInfo` cannot load. The picker shows cities; the column holds `America/New_York`,
  `America/Sao_Paulo`, `Asia/Shanghai`.
- **A naive datetime is rejected** at the API rather than assumed to be UTC or to be the
  appliance's local zone (`AwareInstant`, `api/models_maintenance.py`). *"10:00"* means nothing
  without a place, and an appliance that guessed would schedule Brasília for Riyadh's hour — the
  exact failure D2 exists to prevent.

## 363. `tzdata` is an operating-system package, not a Python runtime dependency (v0.21.0)

- **The constraint was explicit**: mandatory time zones *"with no new Python dependency"*.
- `zoneinfo` is standard library since 3.9 and reads the **system** IANA database. So the appliance
  gains one `apt-get install tzdata` line in `Dockerfile`'s final stage and `pyproject.toml` is
  untouched. The PyPI `tzdata` wheel would have been a second copy of the same database on a
  release cadence nobody watches.
- **The risk this creates, and the instrument for it.** A host without the package has a
  `zoneinfo` that resolves nothing, and every window would fail to compile — silently, at runtime,
  on a machine no test ran on. `tests/test_timezones.py` asserts the curated list resolves on the
  **build** machine, which is not the same machine; :func:`timezone_selfcheck` runs in the
  **running appliance** against the `tzdata` that image actually has and reports a curated entry
  that does not resolve through the operator-warning channel that already carries eight others.
  This is `docs/findings.md` F131's shape exactly — a thing validated where it does not run.

## 364. D5 ships in the same release as D4, because a severity rule cannot precede a severity (v0.21.0)

- **The dependency is mechanical.** D4 lets an operator write *"on host A, collect only critical
  alarms"*. That rule is evaluated at ingest, on a trap that has just been decoded. If nothing has
  placed a severity on that trap by then, the rule admits nothing on any estate — the feature would
  ship, pass its unit tests against synthetic ranks, and do nothing in the field.
- **The measurement that settled it** (II.1): in the v0.20.0 lab, after fourteen cut/repair cycles,
  30 alarms existed, **29 carried an X.733 severity word, and 0 of 30 rows had a severity placed**.
  v0.17.1 had added the standard read to the **census** (the read model), which made the Overview's
  numbers right and left every row unplaced. There is no census at ingest.
- So D5 is not a favour done to a neighbouring feature; it is D4's precondition, and the scope
  order in `docs/plans/releases.md` puts it first for that reason.

## 365. Severity is read from the standard column first, learned second, and unplaced is a value (v0.21.0)

- **Order, stated once**: the trap's own word in the X.733 vocabulary (provenance `standard`), then
  a learned severity field the NE has confirmed (`learned`), then **nothing** (`unplaced`).
- **The standard read is not an inference.** RFC 3877's `alarmActiveResourceId` neighbourhood
  registers a perceived-severity column (`1.3.6.1.2.1.118.1.2.2.1.4`) whose values are the ones
  ITU-T X.733 standardised. Reading it for what the standard says it is needs no learning, no
  confirmation and no ordinality test — which is why it wins over the learned path rather than
  being one more candidate in it.
- **`alarm.severity_source` is added by `0019` and backfilled to `learned`** for every non-NULL
  severity, because the learned path was the only writer that had ever existed. That is a fact
  about the code, not a guess about the data.
- **Unplaced is honest.** No default, no `indeterminate` stand-in. A severity rule refuses a trap
  with no placed severity, and `tests/test_maintenance_window.py` asserts that rather than leaving
  it to be discovered.
- **The defect this exposed beyond the brief.** The severity column was the most-observed varbind
  on every NE, so it crossed `ENTITY_PROMOTE_OBS=200` first and was promoted to the **entity**
  role uncontested — the lowest-scoring of five candidates, winning because it was the only one
  over the floor. `_resolve_entity` then made the finest chain value the dedup instance, so alarms
  became keyed on severity words: the alarm row `id=27` held `inst='major'` with `count=8`, **six ONUs
  collapsed into one row**, and entities named `major`, `cleared`, `critical` and `minor` existed
  in the inventory. `0019` withdraws the entity role from varbinds whose promoted keys are *all*
  X.733 tokens, and `varbind_profile.speaks_severity` stops it recurring.

## 366. An organization is attribution, and the schema says it is not isolation (v0.21.0)

- **D1**: the appliance may monitor two, three or four providers; every element belongs to one,
  every window belongs to one, every list filters by it.
- **II.4 asked for the line to be drawn, so it is drawn in the migration itself**, in a banner:
  *"⚠ THIS IS NOT TENANT ISOLATION, AND NOTHING BELOW MAKES IT ONE."* Correlation still learns
  across every network element; a situation may still form across an organization boundary; no read
  path denies on the column. It is a label answering *"whose equipment is this?"*.
- **Why say it that loudly.** `crosscutting/shaping/scope.py` has carried the same warning about
  visibility scoping since v0.7.0 and it was still being misread four years later. A column named
  `organization_id` **looks** like a tenant key; the failure mode is an operator who believes two
  providers' data cannot mix and finds out from a customer that it did. Claiming isolation this
  schema does not provide would be worse than not having the column at all.
- **`device` deliberately does not gain the column.** A device belongs to whatever NE reports it;
  a second, independently-writable answer to the same question is a second answer that can disagree.

## 367. Organization and scope stay two mechanisms, and F35 is why (v0.21.0)

- **The question II.4 raises**: the appliance already has a visibility-scope resolver. Why not fold
  organization into it?
- **Because F35's rule is that no resolver input may be writable by a scopable role**, and
  `test_f35_no_resolver_input_is_writable_by_a_scopable_role` enforces it. An organization name is
  written through `POST /api/organizations` by an admin. Admin-written is not engine-written, and
  admitting a second admin-writable axis would widen that test's surface for a feature that is
  explicitly not a security control (#366).
- **Two questions, two mechanisms.** Scope answers *"which elements may this principal see?"*;
  organization answers *"whose are they?"*. Collapsing them would make the answer to the first
  depend on an editable label, which is the whole of what F35 forbids.

## 368. Rules of different kinds are ANDed; rules of the same kind are ORed (v0.21.0)

- **D4's default is nothing**: a target under a window with no rule on it collects no trap at all.
  Rules are the exceptions an operator writes, in three kinds — severity, OID subtree, time slot.
- **The maintainer's own example settles the composition.** *"On host B, collect traps only from
  11:15 to 11:20, and only OIDs under `1.3.6.1.4.1.2011.5.25.31.1.1.1.1`."* A trap at 11:17 on an
  unrelated OID must not pass, so slot and subtree **intersect**. Two subtrees on the same target
  are plainly a **union**, because the operator wrote the second one in order to admit more.
- **One sentence, in one place** (`engine/mw/rules.py`), because a composition rule restated per
  kind is a composition rule that will differ per kind within two releases.
- The example is the acceptance test, end to end, in
  `tests/test_maintenance_window.py::test_the_maintainers_example_end_to_end`.

## 369. An OID rule matches on arc boundaries and says where it looks (v0.21.0)

- **Arc boundaries, never string prefixes** (II.3). A rule for `…1.1.1.1` must admit `…1.1.1.1.4.2`
  and must **not** admit `…1.1.1.10`, which `startswith` does: the tenth column of a table is not a
  member of the first column's subtree. :func:`under_subtree` is the whole fix —
  `oid == root or oid.startswith(root + ".")` — and the prefix match is run as a standing injection
  rather than described.
- **Trap-OID or varbind, and the rule carries which** (`MatchOn`). `trap` matches `snmpTrapOID.0`,
  which is what an operator means by *"only link traps"*. `varbind` matches any varbind OID the
  trap carries, which is what they mean when the subtree is a **table column** — the maintainer's
  arc is shaped like `…Entry.column` under Huawei's `hwEntityMIB` and its further arcs read as
  instance suffixes, so the example is expressed with `varbind`.
- **Explicit per rule rather than guessed per estate.** A default that matched both would admit
  traps the operator did not ask for; a default that matched only the trap OID would silently do
  nothing for the maintainer's own example. Neither is a failure an operator can see.

## 370. Who confirms a long window, and why `mw.confirm` is its own capability (v0.21.0)

- **D6**: up to six hours, no confirmation. Over six hours, an editor or admin confirms and the
  window waits in `pending_confirmation` — **collecting nothing** — until they do. An unconfirmed
  window that expires suppresses not one trap, which is II.7's second edge answered in the only
  direction that is safe: the failure mode of "waiting" is noise, the failure mode of "assume
  confirmed" is silence.
- **II.7's first edge — who.** A window created by an **agent** waits for a human editor or admin,
  and the agent may not confirm its own; `Principal.is_token` is the one place that is decided, and
  it reads `kind` rather than guessing from an actor's name. A window created by a **human** editor
  or admin may be confirmed by that same person: the form asks for an explicit second gesture, not
  a second person.
- **Four-eyes is not invented here.** This appliance has no four-eyes policy anywhere else, and
  adding one in the single place nobody asked for it is how a product acquires rules its operators
  cannot predict. Instead `mw.confirm` is a **separate capability** from `mw.write`, exactly as
  #256 separated its pair: `resolve_capabilities` is `ceiling ∩ policy`, so a deployment that wants
  four eyes withholds `mw.confirm` from the role holding `mw.write`. One capability would make that
  arrangement unreachable.

## 371. The ledger and the poll compose, and the ledger is the load-bearing half (v0.21.0)

- **The gap II.2 names**: an NE raises Loss of Signal at 11:40 inside the window and sends the trap
  **once**. Suppressed, the appliance has no record; at 12:00 the window closes with the fibre
  still dark and nothing will ever say so.
- II.2 offers two closures — a state ledger, or D3's end-of-window poll — and asks which. **They
  compose**: the ledger is what the appliance *saw* and costs nothing; a poll is what the element
  *says now* and needs a credential the operator may not have given. An appliance with no poll
  credentials must still surface the fault, so the ledger is the half that carries the property.
- **What the ledger holds**: per `(window, device, class, instance)` — raise seen, clear seen, and
  the two instants. Six scalars. **No varbinds, no severity, no community tag, no payload**, because
  storing those would be collecting the trap, which is what the operator said not to do.
- **The consequence is stated rather than hidden**: an alarm surfaced from the ledger says *"raised
  during the window, never cleared"* and does **not** say how serious it is, because the appliance
  genuinely does not know. Inventing a severity would be prime directive 2's fabrication.
- **Not an alarm, not shown, not correlated, not trained on, not in the dataset.** Two readers
  exist — the end-of-window sweep and the admin-only window detail — and each of the other four
  paths is a standing injection.
- **`ledger_enabled` defaults on and may be turned off**, with the risk in the operator's own words
  on the card: *"a fault that starts during this window and never clears will not be recorded at
  all."* The project's first principle is *"you may, and here is the risk"*, not a switch nobody is
  trusted with.

## 372. A trap collected under a window forms situations and teaches nothing (v0.21.0)

- **Three states, not two.** No window: collect, nothing else happens. Under a window with a rule
  that admits: collect, correlate, show — and **exclude from learning and from the dataset**. Under
  a window with no admitting rule: suppressed, ledger only.
- **Why the middle state exists.** The operator asked to see critical alarms during the work; they
  did not ask for the appliance to learn that a splice technician's traps co-occur. Maintenance
  traffic teaches affinities that are not the network's, and a model trained on them will group
  unrelated elements for the rest of its life.
- **`teaches` is the one new term on the hot path** — `not decision.under_window` — guarding three
  calls that already existed. `tests/test_architecture.py` pins it so the comment and the guards
  cannot drift apart.
- **The ordering defect this found.** `_seed_clear_pair` originally ran *after* the window check,
  so a suppressed `linkUp` was never recognised as the clear for a suppressed `linkDown` and two
  phantom alarms surfaced at window end. It now runs **before** the check and the comment says why;
  the ordering is load-bearing, not incidental.

## 373. D3 slips to v0.21.1 rather than shipping below II.6's bar (v0.21.0)

- **Part VII permits exactly this** — *"if D3 cannot ship at the quality II.6 defines, it moves to
  v0.21.1 with a written plan, and the report says so on its first page"* — and it does; see
  `HANDOFF.md` §1.
- **II.6 calls polling a security surface and sets a minimum**: credentials never in the database
  in the clear, SNMPv3 where the element offers it, a bounded target set, a rate ceiling that
  cannot be raised by a request, and every read audited. That is a credential-handling design, not
  a feature flag, and the release's own scope order puts it behind the analysis.
- **What ships instead is not nothing**: #371's ledger closes the gap that mattered — a fault
  outliving its window surfaces — and does it without a credential. The poll was corroboration.
- **The placeholders are removed, not left.** `poll.read` and `poll.write` and the
  `poll.target.update` audit action are deleted from this release: a capability with no route
  behind it is a promise of a feature nobody built, which `ui/app/registry.js` already refuses for
  screens on the same ground. `engine/mw/ledger.py`'s claim that a poll reading attaches to a
  surfaced alarm is corrected to the future tense it actually holds.

## 374. `models.py` splits mechanically and re-exports by identity (v0.21.0)

- **The one-file claim stands.** SCOPE-0.7.2 §3.4's reason for keeping every request model in one
  file is that the boundary between untrusted bytes and a handler is easier to audit as one list
  than as fragments. A reviewer asking *"what can a caller send this appliance?"* still gets one
  import list and one set of names.
- **The split is the 400-line guard and nothing else.** The window surface is a third of a file on
  its own and `models.py` was already eleven lines from the ceiling.
- **By identity, never by copy**, asserted in `tests/test_maintenance_api.py` for the same reason
  `crosscutting/rbac/__init__.py` carries the same guard: a second definition of a request bound is
  a second place to change it, and the one that is forgotten is invisible until it is exploited.
- **The window surface is stricter than the rest, deliberately.** Phase 2 is an agent that cannot
  read a docstring and corrects its request from the error it gets back, so every refusal names the
  field and the rule, and every enum is a `Literal` so `/openapi.json` carries the permitted values
  rather than the word `string`. An MCP tool generated from a vague schema is a vague tool.

## 375. The release table is brought current, and maintenance windows move from v0.16.8 to v0.21.0 (v0.21.0)

- **The table had gone stale in the exact way it exists to prevent.** `docs/plans/releases.md` calls
  itself *"the single source of truth for what each release is"*, and it ended at **v0.18.1** while
  the tree read `0.20.0`. Two shipped releases had no row, so the document answered *"what is
  v0.19.0?"* with silence and `CHANGELOG.md` answered it with a theme.
- **Worse, it answered a question wrongly.** The **v0.16.8** row claimed `maintenance-windows`.
  That is what #100 built this whole guard for — two documents answering the same question
  differently — and the guard could not see it, because a row with no `<!-- release-claim -->`
  marker anywhere else in the tree is consistent with everything.
- **What ships**: rows for v0.19.0 (`operators-day`) and v0.20.0 (`value-is-the-control`), both
  written from `CHANGELOG.md` rather than from memory, and v0.21.0 (`maintenance-windows`).
- **The v0.16.8 row is re-keyed, not deleted.** `planned-work-deferred` says where the content went.
  Deleting the row would leave a reader who finds `v0.16.8` in an old brief with a hole and no
  explanation, which is the failure #199 names about condensing a record.
- **Why the content moved at all**: the v0.16 block's own reasoning put maintenance windows after
  the severity census, and #364 is the rest of the answer — a severity *rule* needs a severity
  *placed*, which is D5, which had not been built. Shipping windows at v0.16.8 would have shipped a
  filter that admitted nothing on any real estate.

## 376. The scope filter for the window list moves into the query, and the total is built from the same clause (v0.21.1)

- **The bug is F151; the decision is where the filter lives.** `list_windows` resolved the caller's
  scope, ran an unscoped query, and dropped rows in the handler. That is the render-side filtering
  prime directive 6 forbids, and it produced exactly what the directive predicts: a second
  statement — `COUNT(*)` — that did not know what the first had hidden, printed beside the page as
  its total.
- **One WHERE clause, two statements.** `_window_filters()` is a module-level function returning
  `(clause, args)`; the list and the count both call it. Not a shared method, because a reviewer
  asking *"do these two agree?"* should be able to answer from one function's body rather than
  from two call sites' argument lists.
- **A window with no targets is in every scope.** It names no element, so no scope can withhold it.
  That reading was already in the handler's Python and is now the first half of the disjunction,
  where it is reviewable.
- **The handler's drop survives, as the `MAX_SCOPE_PARAMS` fallback only.** A scope of more than
  30 000 elements binds no id list, and truncating one would answer a different question quietly —
  `window_markers` and `severity_census` both make this same choice. The count answers the
  oversized case by projecting `(window_id, ne_id)` pairs and counting in Python, which is
  affordable here and nowhere else in this codebase: `maintenance_window` holds **declared** work,
  not traffic.
- **What was considered and rejected**: returning `total: null` for a scoped caller. It is honest
  and it makes the console's *"showing 5 of 23"* unrenderable for exactly the principals most
  likely to be reading a filtered list.

## 377. The idempotency replay answers with the public half, not a 404 and not a refusal (v0.21.1)

- **The key is unique across the appliance, not per caller**, and that is deliberate: a retry after
  a timeout must find the window whoever holds the token retried with. It makes
  `POST /api/maintenance-windows` the one route that can hand a caller a window they did not ask
  for by id, which is how F152 happened.
- **Three answers were possible** for a key belonging to work outside the caller's scope:
  1. **409, "this key is taken"** — refuses the retry and tells them the key exists, which is the
     oracle without the usefulness;
  2. **create a second window** — impossible; the partial unique index exists precisely to stop it,
     so this is a 500;
  3. **`200`, the public half** — the key is taken, the window exists, its timing and status are
     public to every role already (prime directive 4), and its name, owner and organization are
     not disclosed.
- **Three is chosen** because it is the only one that is both a working retry and a non-disclosure,
  and because prime directive 4 has already decided that a window's *existence* is public. The
  redaction it applies is the redaction a viewer gets from the list, which means there is one
  answer to *"what may a caller see of a window they cannot open?"* rather than two.
- **`in_scope()` is a method on `WindowAccess`, not a second copy of the check.**
  `tests/test_governance.py::test_every_indirect_scope_call_really_resolves_the_scope` reads the
  source of every method the write-perimeter guard trusts, and it now enumerates the one permitted
  level of delegation. A guard that accepted *any* helper name would be the name-matching guard it
  exists to replace.

## 378. A scope denial names the action the caller attempted (v0.21.1)

- **Nine handlers shared one literal**, so the audit log said `maintenance.window.update` for a
  read, a confirm, a cancel, an end and an extend (F153). The perimeter's docstring already stated
  the rule the code was breaking.
- **`maintenance.window.read` is written only as a denial**, and the catalog entry says so. A
  successful read of a window is not audited — this resource is not a sensitive read like
  `quarantine.read`, and auditing every card an operator opens would bury the denials that matter
  in a log of ordinary work.
- **The action is a parameter rather than derived from the request.** Deriving it from the method
  and path would re-implement the route table in the helper, and the one place it went wrong would
  be a path the router matched differently from the string.

## 379. The Overview gets a planned-work card, and it is built so that it cannot take the dashboard down (v0.21.1)

- **The Overview answered *"what is broken?"* completely and *"is any of this on purpose?"* not at
  all.** A quiet estate at 02:00 looked identical whether nobody had touched it or somebody had a
  window open over half of it. The per-device marker (F146) answers that once you are already
  looking at the device; this answers it before you go looking.
- **A running window leads, and it is a sentence rather than a row.** It is the only state that
  changes how the rest of the screen should be read: while it is in force, the alarm counts above
  it are incomplete by construction. Scheduled work is context; running work is a caveat.
- **Three upcoming rows, then a link.** A fourth is a scroll on a summary whose subject is one
  click away.
- **Its own fetch, its own error state, its own failure.** `/api/maintenance-windows` needs
  `mw.read`; a deployment that withheld it, or an appliance mid-migration, answers 403 or 500 here.
  This is v0.12.0's `Promise.all` lesson as a component boundary — the panel renders one quiet line
  and the other panels are untouched. **A blank Overview during an incident is the worst thing this
  console can do**, and a card added for convenience must not be able to cause one.
- **A redacted row still shows that the window exists** — *"Maintenance on 3 hosts"* — because
  prime directive 4 does not stop at the device card.

## 380. Host readings are persisted, and the Overview's range reaches SQL (v0.22.0)

- **The defect (F154, item 5).** The Overview's range control offered 15 minutes to 7 days, and the
  four host charts drew the same in-memory two-hour ring whatever was picked. A restart emptied it.
  The control changed the axis labels and nothing else.
- **`host_sample` (migration 0022), one row per 30 s sample, pruned at seven days** — the longest
  range offered, so a row older than that could never be asked for. `WITHOUT ROWID`, keyed on the
  instant: one INSERT and one bounded DELETE per sample, off the ingest path.
- **`GET /api/resources?range_s&buckets` answers bucket means in SQL**; the queue is the bucket's
  MAX, because a mean draws a burst that filled the queue as a quiet bucket. An unsampled bucket is
  `null`, never `0` (#289). `measured_from` says how much of the window was measured.
- **The window ends on a bucket boundary**, so two polls inside one bucket read the same buckets and
  the chart does not shimmer; it also makes the response stable enough for the declaration tests.
- **The browser ring was removed**, not kept beside it: two sources for one chart is how the chart
  came to disagree with its range. The top bar's sparklines keep the appliance's own two-hour ring,
  which is what a glance needs.

## 381. The Timeline is bounded by its window, never by a row count (v0.22.0)

- **The defect (F155, items 13-15).** `/api/timeline?limit=1000` returned the rows most recently *seen*
  and the axis followed them: on the lab, **1 000 marks spanned 124 seconds** under a control that
  said a day, and a hundred raw rows listed the trap OID first.
- **Three reads under `/api/activity/*`** — per-band raises for the Overview, per-element lanes, and
  bursts (consecutive marks of one trap on one element less than 5 minutes apart are one row with a
  count, via a `LAG`/`SUM` window). Each counts everything inside the window in SQL; each is paged
  or bucketed, never truncated. Measured after: 2 027 marks in 2 h fold into 69 rows.
- **Every filter is a WHERE clause through `_timeline_scope`**, the one construction of "which alarms
  may this principal see" (F35, F38). An element outside the scope answers what a nonexistent one
  answers.
- **A fault that keeps firing is counted as re-reported.** A repeating trap increments an alarm
  rather than raising a new one, so a second cut left no mark and the screen said "nothing was
  raised" during an outage — found in the live pass. `repeated` counts alarms raised before the
  window and seen in it.
- **d3 is gone** from this screen; the lanes are a hand-written strip the DOM harness can read.

## 382. The situation lifecycle is a table, and only attention promotes (v0.22.0)

- **The defects (item 9).** Renaming a situation promoted it `new -> open`, recording a label typed
  in passing as "somebody worked this". An operator's split created its new situation as `new`,
  showing what an operator had just built as "nobody has looked".
- **`TRANSITIONS` in `store/situations.py`** names every act and its edges; `ATTENTION` is derived
  from it (every act with a `new -> open` edge) rather than listed. `rename` has no edge.
  `operator_split` creates `open`; `correlate` and `surface` create `new`.
- **`promote_situation(sid, ts, act)` refuses an act without the edge** (`ValueError`), and every
  caller names its act, so a route that forgot to promote or promoted by accident is visible in a
  one-line diff. `tests/test_transitions.py` walks every edge.

## 383. The graph is hand-written and deterministic, and d3 leaves the tree (v0.22.0)

- **Items 6, 10, 11, 12.** The force layout never settled the same way twice, labels could not be
  read without zooming, clicking a host did nothing, the canvas was not reachable by keyboard or by
  the test harness, and the screen needed paragraphs to explain it.
- **Item 10's accessibility statement did not vanish; it stopped being true.** It said the drawing
  was not keyboard-operable and had no screen-reader equivalent. Both are fixed, and what remains
  worth saying is the drawing's accessible name (*"Network graph: 23 elements, 3 learned
  relationships. Each element is a button."*).
- **`layout.js` places nodes from the topology alone** — connected components by a bounded
  Fruchterman-Reingold run from a seeded start, unlinked elements in a grid band — so the same
  estate draws the same picture whatever order the API returns it in. Labels are chosen per width
  (`s`, `m`, `l`) so that labels do not collide on a phone.
- **Nodes are `<button>`s** with an accessible name ("127.0.0.4: 501 active alarms, 2 learned
  relationships"). Selecting one writes `?ne=` and opens the element panel (its situations and
  recent traps); the selection is a permalink.
- **One table, "Elements by load"** replaces the two that said the same thing (item 12).
- **d3 (279 706 bytes), `vendor.js` and the lazy loader are deleted**, with their NOTICE entry,
  licence and checksum. The shipped UI loads one script, `/app.js`, and a guard says so. No charting
  or map library replaces it.

## 384. OID matching is on arc boundaries, in one place (v0.22.0)

- `known_oids.under_subtree(oid, root)` is `oid == root or oid.startswith(root + ".")`, and
  `known_oids.ancestors(oid)` walks upwards by whole arcs. The maintenance-window rules and the
  catalogue both use them; `engine/mw/rules.py` re-exports rather than redefines.
- **The mistake has no code path**: a rule on `…2011.1.2` covers `…2011.1.2.1` and can never cover
  `…2011.1.12`. `tests/test_catalogue.py::test_a_branch_rule_stops_at_an_arc_boundary` is the guard,
  and dropping the dot turns it red.
- **The branch browser** (`GET /api/catalogue/tree`) lists children by the next arc, and at the
  enterprises root lists every IANA vendor the appliance knows, so a rule can be placed on a vendor
  before a single trap from it has arrived.

## 385. The Trap catalogue: rules on an OID or a branch, resolved at read time (v0.22.0)

- **Items 16-18.** The classes screen was an unbounded list of OIDs an operator could name one at a time after
  traps arrived. It is now a catalogue: search, a branch browser, a table showing which rule wins
  for each class, and an import.
- **`class_rule` (migration 0023)**: `(oid, subtree, name, severity, vendor, source)`, unique per
  `(oid, subtree, source)`, `source` in `declared | imported`.
- **Precedence**, decided in `Catalogue.resolve`, independently for the name and the severity:
  1. the per-class declaration (`label`);
  2. rules matching the OID, most specific first — exact, then the deepest subtree, then shallower;
     at the same node `declared` before `imported`;
  3. what the appliance knows untold — a standard trap's name, the severity the trap carried or
     learned;
  4. nothing: **unplaced**, which stays a visible state.
- **Resolution is read time.** A rule changes what a class is called and how it is graded on
  screen. It never rewrites an alarm, a grouping, a maintenance-window collection or any
  `dataset_*` row: **imported data is not evidence**, and
  `tests/test_catalogue.py::test_an_imported_rule_never_reaches_evidence` counts them.
- **Import** (`POST /api/catalogue/import`): CSV or text with a header naming `trap_oid`, delimiter
  sniffed from `, ; tab`, parsed by the standard `csv` module — **no MIB compiler, no dependency**.
  Bounded (256 KiB checked before the body is read, then while streaming; 5 000 rows; 2 s), every
  row validated with line, field and rule, **all-or-nothing**, idempotent per OID, audited with the
  file's digest, and undone in one step (`DELETE /api/catalogue/imported`) that leaves declared rules
  standing. Capabilities `catalogue.write` and `catalogue.import` are separate (editor), so a
  deployment can grant the form without the bulk path.

## 386. Severity is a shape, a colour and a word, on the X.733 scale (v0.22.0)

- **Items 3 and 4.** The glyphs `▲ ◆ ● ▬ ? ∅` were geometry, not severity, and rank 3 read `low` where the
  vocabulary says `warning`.
- **One chip (`widgets.SeverityChip`)**: an octagon, a triangle, a diamond and a square for the four
  placed bands; an empty ring for `indeterminate` (the element's own "I do not know"); a broken
  ring for `unplaced` (the appliance never read one). Every chart line carries the same shape and
  a distinct dash, so the Overview's per-band chart survives greyscale.
- **`unplaced` is its own band everywhere** — census, chart, element panel — never folded into a
  placed band and never dropped from a total.

## 387. Dismissing a warning is a per-user snooze, and security posture is never silently invisible (v0.22.0)

- **Item 1, pushed back.** The request was "let me dismiss notifications". The warnings are
  re-evaluated on every poll from the appliance's state, so a delete would come back in 30 s — and
  a dismissible *"traffic is accepted from anywhere"* is the warning most worth not dismissing.
- **`notice_snooze` (migration 0024)**: per user, keyed on the warning's text digest, 24 h, 7 d, or
  "until it changes" (the text is the key, so a changed warning returns). Audited.
- **A security-posture warning's snooze always expires** (24 h or 7 d; "until it changes" is a
  422). `crosscutting/posture.py` defines those texts once, and the runner emits them from there.
  **An admin always sees who has snoozed one.** The bell keeps a muted count of snoozed warnings.
- **Only a warning currently shown can be snoozed**: a digest of text nobody is shown is a 404, so
  the route is not an oracle for what the appliance might warn about.

## 388. The "outlived a maintenance window" marker stays, scoped, and can be acknowledged (v0.22.0)

- **Item 8, pushed back.** The request was to remove the marker. Measured: surfacing was correctly
  scoped (only alarms still active when a window closed), but the marker never expired. **A fault
  that outlived a maintenance window must surface**, so it stays.
- **Scoped**: drawn while the alarm is active, unacknowledged, and has not been re-reported since
  it was surfaced (`last_seen <= surfaced_at`). A recurrence is a fault of now.
- **Acknowledged**: `POST /api/alarms/{aid}/outlived/ack` (`alarm.acknowledge`, editor, scoped,
  audited) records who saw it. The alarm stays active and stays in its situation; the ack is not in
  any dataset table. A re-surfacing resets it.

## 389. A running maintenance window can be ended, extended and shortened, never rewritten (v0.22.0)

- **Item 19.** A window's row expanded to nothing actionable, and editing reused a form that would
  have let an operator move the start of a window already in force.
- **`WindowDetail`**: a timeline bar, both clocks, targets with their rules, history, and the
  actions the state permits — End now (two steps), +30 min / +1 h / +2 h, Shorten for an active
  window; Edit, Confirm, Cancel for a scheduled one.
- **While active, the start, zone, patch band, targets and rules are frozen** (409, naming the
  field): changing them would make the minutes already past answer to a window that was not the
  one in force. Name, description and visibility may change. A *changed* end in the past is a 422
  ("use End now"); re-saving a window whose end has just passed is not.

## 390. The regional heat map is a schematic site map, and it is its own release (v0.22.0)

- **Item 11's second idea**: a map of the region actually affected. Three versions were weighed.
- **A geographic map is rejected for this appliance**: it needs map tiles from an external provider,
  a licence, and egress from a NOC that may be isolated — and the console's CSP forbids external
  fetches. Loosening the CSP for tiles is a security decision this product will not make for a
  picture.
- **A schematic site map is the right version**: the operator places elements on a blank canvas or
  on an image they upload (a floor plan, a network diagram), and the heat is drawn over it. No
  provider, no licence, no egress.
- **It is not in this release**: it needs a location on the asset (a schema and a UI for entering
  it) and an upload path for the image, which is a plan of its own. Nothing here fakes it — no
  invented coordinates. The deterministic graph (#383) is the estate view this release ships.

## 391. Severity is a level, not a shape; and the console's files are revalidated (v0.23.0)

- **Supersedes the glyph half of #386.** Circle for critical, triangle for major, and so on asked
  the operator to learn an arbitrary code. A severity is an *ordered* quantity, so it is drawn as
  one: four bars filled to its level — critical 4, major 3, minor 2, warning 1, indeterminate 0,
  unplaced dashed — beside its colour and its word. Ordered, legible without colour, and read the
  same way as a signal meter. One component (`SeverityLevel`) draws it everywhere.
- **Why the old glyphs survived a release that had removed them**: the UI's files carried no
  `Cache-Control`, so a browser kept the previous `app.js` heuristically. Every console file is now
  served `no-cache` with a content `ETag` (sha256), and answers `304` to `If-None-Match`: the
  browser asks every time, downloads only what changed, and an upgrade is seen on the next load.

## 392. The Timeline narrows by organization, element, trap and situation, in SQL (v0.23.0)

- `organization_id`, `oid` (a branch, on arc boundaries, #384) and `sid` are query parameters of
  `/api/activity/*`, ANDed onto the caller's scope in the WHERE clause (`store/narrow.py`). Nothing
  is filtered in the render.
- The filter bar shows every active filter as a chip that removes it. The element list narrows to
  the organization chosen; the trap field takes a catalogue name or any OID.

## 393. "What is happening" counts ACTIVE alarms over time; a Top 10 ranks the assets (v0.23.0)

- **The defect**: the chart counted *raises per bucket*. Ten critical alarms raised at once and
  still active drew a spike and then zero — which reads as "resolved". The operator's question is
  how many are active, so that is what is drawn: a sweep over each alarm's interval
  `[first_seen, cleared_at)` gives the count active at the end of each bucket, per band, with the
  census's severity precedence. The last point equals the severity card, by construction.
- Drawn as a stacked area, critical at the bottom; the header states the level *now* and never a
  sum over the window (adding up how many were active at 24 points means nothing).
- **Top 10 assets**: `GET /api/activity/top` ranks elements by alarms active now in the severities
  chosen — Critical, + Major, + Minor, All — each with its trend. The count links to the element's
  timeline, the name to the graph. Ranked in SQL, scoped.
- The Overview is a 12-column grid whose rows are level: no card leaves a hole beside it. The
  situations card moved up and summarises New and Open with the six newest.

## 394. The network graph zooms, pans and finds; the element panel is a panel (v0.23.0)

- Wheel, `+`/`−`, double-click and pinch zoom to 12×; drag and the arrow keys pan; `0` or ⤢ fits.
  Nodes keep their size when zoomed, so dense clusters separate; every label shows from 2.5×.
- A find box (address or name) centres the element at 3× and opens its panel. A drag never selects.
- The panel sits beside the map at the map's height and scrolls on its own: name, total and band
  chips, live situations, the last day's traps, and two actions. Below 900 px it stacks.

## 395. Entities is an inventory (v0.23.0)

- The screen listed addresses with "1 entity" beside each. It now answers what an inventory is
  asked: the estate's counts (each one a filter), search, organization, sort, and one row per
  element with its severity mix, live situations, learned components and last trap.
- Opening an element shows its last day of active alarms, its busiest components, and links to the
  Graph and the Timeline. The identification evidence and the two admin resets are kept, behind
  one disclosure: they repair a decision, and nobody reads them to work an incident.
- `GET /api/inventory` builds the table in a fixed number of grouped reads (the old route issued one
  query per element); `GET /api/elements/{ne_id}/components` is targeted and 404s out of scope.

## 396. A situation's sequence of events, for the RFO (v0.23.0)

- `#/timeline?sid=N` shows the situation's alarms as an ordered chain: one step per (element,
  trap), with its offset from the first — to the hundredth of a second, since a storm's chain is
  that fast — its count and severity, on a real time axis. The first step is marked as where the
  chain starts: the likeliest trigger, which is a reading and not a verdict.
- "Copy as text (RFO)" gives the same rows as plain text for the outage report.
- Trap names come from the catalogue rules as well as learned labels, so a step reads as a name,
  not an OID.

## 397. A maintenance window discards what it covers; reporting what outlived it is opt-in (v0.24.0)

- **Supersedes the default of #371 and #388.** The maintainer set up a test window, sent traps,
  and saw no situations during it — then one alarm per trap when it closed. That is the ledger doing
  what #371 designed, and it is the wrong default: the purpose of a window is that what it covers is
  not processed, unless the operator wrote a rule (severity, time slot or OID subtree) saying so.
- `ledger_enabled` now defaults to **off** (API and form). A window created without it discards
  what it suppresses, during and after. Existing windows keep the value they were saved with.
- **Opted in, it reports one fact about one window**: everything it saw raised and never cleared
  surfaces as the members of **one situation** for that window, not one situation per fault.

## 398. The Overview's charts, tightened (v0.24.0)

- **The critical count reads 0, never `—`, once a census has arrived.** `—` was meant as "not
  graded", but beside "of 98 active alarms" it read as broken. Ungraded alarms are counted on their
  own row, *unplaced*, directly below.
- **The active-alarm chart has headroom**: its top is a round number at least 12 % above the peak
  (100 reads on 0–120), with four dashed gridlines labelled on the left, each band a translucent fill
  under a solid edge, and a vertical cursor on the bucket under the pointer — the conventions of a
  Grafana stacked time series, so the top of the stack is never the frame.
- The estate graph is bounded (240–340 px) and sits in the narrower column; the "keeping up" card
  prints its verdict line only when there is a problem.

## 399. The network graph pans freely (v0.24.0)

- The view centre may be anywhere inside the drawing at every zoom, 1× included; it was clamped so
  that at 1× the map could not move at all.
- **The drag itself lost movement**: each pointer move read the view from component state, which
  Preact applies at the next render, so several moves between two frames each started from the same
  stale view. The component now keeps the view the next gesture starts from synchronously. Measured
  in Chromium: a 10 % drag moves the map 10 %.

## 400. A built-in trap pack: the vendors' names, and a default severity (v0.24.0)

- **Plug and play.** An operator should not have to type `hwEntityStandbyStatus` for
  `1.3.6.1.4.1.2011.5.25.31.1.1.1.1.3`. The appliance ships the names from the vendors' own MIB
  modules: 15 117 notifications of 28 network vendors (Huawei, Cisco and Cisco ONS, Juniper, Nokia
  SR OS and 1830 PSS, ZTE, H3C, Ciena, ADVA, Arista, Fortinet, Palo Alto, Extreme, Ericsson,
  Datacom, Raisecom, Ruijie, Coriant, Alcatel-Lucent, HPE, MikroTik…) and the standard IETF modules,
  and 115 771 objects those modules declare — the varbinds their traps carry.
- **Built by a tool, from sources a reader can open**: `tools/trappack_build.py` parses the MIB
  text (SMIv1 and SMIv2), resolves every notification to its numeric OID (RFC 3584 for v1 traps)
  and writes two deterministic gzipped TSVs into `ingest/`. This release was built from the vendors'
  own modules as collected in https://github.com/librenms/librenms `mibs/` at commit
  `a28d084223d30d10f8ac65715753eecf34792803`; the vendors' web sites are unreachable from the build
  environment. Each row names the module it came from.
- **What changed since #339.** #339 refused vendor rows because no row could be checked against a
  reachable source, and because a severity asserted on a vendor's behalf is the failure prime
  directive 1 forbids. Both conditions are now met differently: every OID and name is checkable
  against a module at a pinned commit, and **no severity is attributed to a vendor** — the grade is
  this project's published default, shown as `built-in`. #339's other guarantee holds unchanged:
  no MIB file enters the repository (`tests/test_supply_chain.py`); the pack carries derived rows
  (OID, name, module name), not MIB text.
- **The severity is a default, and says so.** A MIB almost never states a severity, so each
  notification name is graded by a published category table (`ingest/trappack.CATEGORIES`): power,
  board and signal failures critical; links, sessions, fans, temperature, optics major; utilisation
  thresholds minor; configuration, login, topology warnings; recoveries `cleared`. A name no category
  matches is left ungraded (3 969 of them) rather than guessed.
- **The lowest rung.** An operator's declaration and any declared or imported rule, at any depth,
  beat the pack; the severity a trap carried and a learned severity field beat its default. Source
  `builtin` everywhere a provenance is shown; it is not a row, so it cannot be listed or withdrawn,
  only outranked.
- **Free at ingest.** Nothing on the trap path changes. The notifications load once at startup
  (~0.4 s, ~10 MB) into a dict the catalogue reads with one lookup per class, memoised; the objects
  load only when a varbind name is first asked for. `make eval` is byte-identical.

## 401. A person has a display name, and a new account chooses its own password (v0.25.0)

- `user.display_name` (0025): what the console shows beside a face — the navbar, the People list,
  a situation's history. The username stays the sign-in, unique and unchanged; NULL shows it.
- Editable by the person (`POST /api/me/profile`, `self.read`) or by an admin
  (`POST /api/users/{uid}/profile`, `users.manage`), audited as `profile.update` / `user.update`.
- **An account an admin creates must set its own password at first sign-in.** The admin typed the
  first one and knows it; the bootstrap admin already went through the same flow. The forced change
  rides `POST /api/login` with `new_password`, as it always has.

## 402. Profile photos: re-encoded in the browser, re-checked on the server, cached by digest (v0.25.0)

- **In the browser** (`ui/app/avatar.js`): the chosen file is decoded, the centre square cropped
  and drawn at 192 px on a canvas, and the canvas's re-encoding (WebP, else PNG) is what is sent.
  That strips EXIF (location included), colour profiles and anything appended to the file. The
  preview is the canvas, so `img-src 'self'` needs no `blob:`/`data:` exception.
- **On the server** (`crosscutting/avatar.py`), with no image library: the format from the magic
  number (PNG, WebP or JPEG — SVG is refused by construction), the dimensions from the format's own
  header (16–320 px a side), at most 64 KiB, read with a cap so an oversized body is refused before
  it is held. The declared `Content-Type` is ignored.
- **Stored** in `user_avatar`, a table of its own, so listing people reads the digest and never
  the image; deleting the account deletes it. **Served** as the type it was checked to be, with
  `nosniff`, `Content-Security-Policy: default-src 'none'; sandbox`, an ETag, and
  `Cache-Control: private, max-age=31536000, immutable` under `?v=<digest>` — each browser fetches
  each photo once. Nothing is held in the server's memory; 300 photos are a few MB of database.
- **Who may see whose**: your own always; another person's only for a role that may see who other
  people are (`shaping.sees_people`, the rule the history's names already follow, #269). A refusal
  and an absent photo are the same 404.
- **No photo** is initials on a colour derived from the username, drawn by CSS: zero bytes.

## 403. People & access: Users, Service tokens and Governance on one screen (v0.25.0)

- The three administer screens answered one question from three places. They are the tabs of
  **People & access**: People, Roles, Service tokens, Visibility. The old addresses open the
  matching tab.
- **A person's access is edited on the person.** Choosing a role checks that role's capabilities,
  grouped by category; unchecking one makes the access *custom*, stored as that person's entry in
  the capability policy. **Roles** edits each role's baseline in the same grid.
- The model is unchanged and still cannot escalate: every entry is an intersection with the role's
  compiled ceiling (#53). A capability above the ceiling is drawn locked with the role that holds
  it; one the role's baseline removed is drawn off for the whole role; an admin's recovery set is
  drawn kept.
- `POST /api/rbac/subject` writes one subject (`role:<name>`, `user:<id>`, `token:<id>`) as a new
  version of the whole policy through the one write path (`_write_policy`): versioned, audited with
  before and after, restorable from the history. `GET /api/rbac` also returns each capability's
  minimum role and the subjects the policy names, so the console never parses the document.
- The visibility scope stays a small JSON document on its own tab; "not tenant isolation" stays on
  the screen, not behind a tip.

## 404. Service tokens say what they are for (v0.25.0)

- `api_token.purpose` (0025): a token is named for the identity it acts as; the purpose says why it
  exists, so the list is readable a year later.
- The value is shown once, with a copy button and a working `curl` example; each token can be
  narrowed like a person (`token:<id>`), and revoked from a one-line control that opens the
  consequence before anything can be applied.

## 405. What decides links: a shipped model by default; the additive formula is opt-in (v0.26.0)

- **Decision**: three families can decide, chosen in Settings → Correlation and stored append-only
  in `decider_setting` (0026): the **shipped model** (the default on every appliance, new or
  upgraded), a **site model** (the shipped model adapted to this appliance's labels, #411), and the
  **additive formula** (v0.25.0's four weights and threshold, unchanged, opt-in). A switch needs a
  reason and is audited (`decider.set`); switching to *site* re-derives the paired judgement on the
  server and is refused (409) unless it is `BETTER` — the request names a mode, never a verdict.
- **Fail-safe**: a shipped model that is absent, malformed, or does not match its manifest's
  SHA-256 is refused with the reason; the engine then runs the additive formula as configured (the
  active configuration, else the coded defaults), so every situation still records the
  configuration that formed it, and says why in the bell. Correlation never stops for want of a
  model.
- **What each family gets**: a trained model gets two-stage recall and correlation clustering
  (#418); the formula keeps the 120-second window and connected components, because that is what
  its documentation promises and an operator who opts back into it gets what the page says.
- **Applying a v0.14.0 promotion** (`POST /api/promotion`, `applied`) now also writes `site`: a
  promoted model was fitted on this site's labels, so it is a site model.
- **Reachability is tested**, not asserted: `tests/test_decider.py::
  test_the_additive_formula_is_opt_in_and_still_reachable` is one of Part VIII's injections.

## 406. A closed situation teaches nothing; a learning epoch is an hour of stream time (v0.26.0)

- **Decision**: `learn.py` no longer reinforces class and entity affinity from the membership of a
  closed situation, and its epochs are hours of *stream* time rather than situation closes.
- **Reason**: a closed situation's membership is the running decider's own output. Learning from
  it makes every feature a function of the incumbent's past decisions — `incumbent_linked` by
  another name — so a model trained on those features learns to agree with whatever decided
  before it (Part VI.4). Stream-only statistics are the same whatever decided, which is also what
  lets the offline replay build training pairs once and evaluate any decider against them.
- **Cost accepted**: affinity learns more slowly on a quiet appliance. Episode memory (#418) carries
  the recurrence signal instead, from co-occurrence counted in separate occasions.

## 407. The model family: a boosted generalised additive model, in pure Python (v0.26.0)

- **Decision**: `engine/model/gam.py` (serving) and `gam_fit.py` (fitting): cyclic gradient boosting
  of per-feature step functions, at most three leaves per step, stochastic row subsampling, and up
  to four pairwise interactions chosen by the FAST heuristic, centred so the intercept carries the
  base rate — the GA²M/EBM construction (Lou, Caruana & Gehrke, KDD 2012; Lou et al., KDD 2013;
  Friedman, *Stochastic gradient boosting*, 2002; InterpretML's EBM). No dependency.
- **Why this family**: its decision is a sum of per-feature lookups, so the explanation of every
  link is **exact** — the terms add up to the logit — not a post-hoc approximation (Part VI.1). It
  serves in a handful of dictionary reads per pair, on the ingest path, with no lock or I/O. A
  tree ensemble of the same accuracy would need an approximate explainer; a neural model would
  need a dependency and would still need one.
- **Kind**: `gam` in `model_version.KIND_GAM`, beside the v0.14.0 kinds, which stay loadable.

## 408. The generated training set: families, held-out families, what it cannot produce (v0.26.0)

- **Decision**: `eval/synth/` generates appliance histories — a seeded estate (vendors, elements,
  ONUs, links), incident families (fibre cut, optical degradation, power, BGP after link, card
  failure, flaps, maintenance, storms, concurrent incidents, …) and randomised nuisances (noise
  traps, chatter, clock skew, missing clears, interface-addressed peers) — encodes every trap as
  BER, parses it with the appliance's own parser and runs it **through the real `Engine`**, so
  the features trained on are the features served (no train/serve skew).
- **Splits** (`dataset.py`): streams, never pairs, are the unit — an incident's pairs never straddle
  train and test. `train`, `train_long` (older 70 % for training, newer 30 % as `test_time`),
  `valid` (the only data tuning ever reads), `test_iid`, `test_concurrency`, and two **whole
  held-out families** sets, `test_optical` and `test_protocol`, whose families never appear in
  training or validation.
- **Never tuned on** `eval/corpus`, the lab, or any test split. The bar (#409) is fixed from
  validation before the test splits are read once.
- **What it cannot produce**: a real vendor's undocumented trap semantics; operators' naming
  habits; topology the estate model does not have (DWDM, microwave, SD-WAN overlays); incident
  families nobody wrote; the joint distribution of a real network's faults. The held-out families
  measure generalisation *across the generator's own families*, which is necessary and not
  sufficient; the site adaptation (#411) is how a real network corrects it.

## 409. Features are ablated; grouping is chosen on operator effort; the bar is fixed before the test (v0.26.0)

- **Ablation** (`eval/synth/train.py`): every candidate feature is fitted with and without; one
  whose removal does not worsen validation log loss by at least 0.0005 nats is dropped. Measured on
  the shipped run (60 000 training and 30 000 validation rows, baseline 0.1404 nats):
  `class_episodes` (−0.0017: it hurt), `item_episodes` (−0.0001) and `same_ne` (+0.0002 —
  `entity_affinity` already carries it structurally) are dropped; `dt` (+0.0594) matters most by an
  order of magnitude, then `ne_episodes` (+0.0042), `entity_affinity` (+0.0038), `class_affinity`,
  `burst`, `same_class` (each ≈ +0.003); `hour` (+0.0006) is the weakest kept. Twelve are kept.
  The numbers are in the manifest and charted on the Judge screen.
- **Grouping is chosen on the operator's repair work**, not on the mean of four rates. The first
  objective was dominated by the ~2 250 single-alarm noise incidents in the validation streams and
  by the concurrency pairs, so it drove the join bias to the edge of its grid and split 43 % of
  real incidents. `repair_gestures` — one merge per extra piece of an incident, one move per
  foreign incident in a situation, per incident — prices a split and a contamination the way an
  operator pays for them. The biases are the **fewest gestures among the settings that pass every
  check of the quality bar on the validation streams** — its pooled checks on the pooled streams,
  its per-family checks on every family in them. The first rule (only `split_bag_intact_rate` ≤ the
  formula's) is what made the first test reading miss the bar; #420 records it.
- **Diagnosed before it was chosen**: of the activations that ended up away from their incident,
  the largest share had a same-incident candidate the model scored as linked but the situation's
  mean evidence did not clear the bias (grouping), then the model scoring every same-incident pair
  against (model), then no same-incident alarm recalled at all (recall) — the last dominant only
  for `port_flapping`, whose earlier raise has cleared. A top-k join statistic only slid along the
  same frontier, so it was not adopted.
- **The quality bar** (`QUALITY_BAR`) was fixed from the validation streams, from the paired
  stream-bootstrap of model − formula (95 %): pairwise F1 +0.005 [−0.001, +0.012], over-merge
  +0.020 [+0.014, +0.028], under-merge −0.032 [−0.044, −0.022], split-bag −0.016 [−0.133,
  +0.137], negatives respected +0.069 [+0.020, +0.145], repair gestures ×0.725 [0.659, 0.809].
  Tolerances are about twice those intervals. On every pooled test split: F1 and ARI ≥ 0.80 and
  ≥ formula − 0.02; over-merge ≤ 0.15 and ≤ formula + 0.05; under-merge ≤ 0.20 and ≤ formula;
  split-bag ≤ formula + 0.10; negatives respected ≥ formula − 0.02; repair gestures ≤ 0.90 ×
  formula. On every held-out family: repair gestures ≤ formula, under-merge ≤ formula + 0.05,
  over-merge ≤ formula + 0.10. **The argument is relative on purpose**: the model replaces the
  formula as the default, so the bar is that it does less harm than what it replaces, and on a
  family it never saw it costs operators no more repair work.
- **Missed means not written**: `make train` exits non-zero and writes only
  `linkmodel.manifest.json.candidate`, with every check and its value.
- **What the bar does not claim**: that the absolute numbers are good. On validation the model
  still splits a large share of the incidents of slow families (site power, NE reboots, planned
  work); the bar says it splits fewer than the formula and costs less repair, not that the problem
  is solved. The Judge screen shows the per-family numbers beside the headline.

## 410. A cleared situation is held open for a bounce (v0.26.0)

- **Decision**: when every member of a situation has cleared, it is not resolved at once; it stays
  live for `CLEAR_HOLD_S` = 300 s, and an alarm that re-raises inside the hold rejoins it. The
  maintenance sweep resolves it (`self_cleared`) once the hold has passed with nothing raised.
- **Reason**: measured on generated flapping and power-bounce families, immediate resolution split
  one incident into several situations — the dominant under-merge cause after the window itself.
  Five minutes is the X.733/ITU-T M.3703 practice of alarm hysteresis, applied to situations.

## 411. Site adaptation is a paired comparison; its floors replace `operators ≥ 3` (v0.26.0)

- **Decision**: a site model is judged against the shipped model on **this site's newest labelled
  incidents** (held out by time, 30 %), paired per incident on log loss, with a 95 % bootstrap
  interval over incidents; plus a **do-no-harm** check on 2 000 generated benchmark pairs packaged
  in the manifest (the site model may not be worse there by more than 0.02 nats). `BETTER` needs
  the whole interval below zero. Floors: 20 labelled incidents, 6 in the held-out newest part, 4
  splits asserting a negative, labels from 3 distinct days.
- **Why these numbers**: a paired comparison's power comes from the per-incident differences, not
  from how many people made the labels. With *n* held-out incidents the 95 % interval's half-width
  is about t₀.₉₇₅,ₙ₋₁ / √n standard deviations of the per-incident difference: at *n* = 6 that is
  2.571 / 2.449 ≈ 1.05 SD, so six is the least that can declare anything — a difference smaller
  than one SD returns `INSUFFICIENT_EVIDENCE`, never a false `BETTER`. Detecting a one-SD
  improvement with 80 % power needs about ten ((1.96 + 0.84)² ≈ 7.8, plus the t correction), which
  a site reaches as labels accumulate; 20 incidents overall keep the training part at 14 or more.
  Four negative-asserting splits keep both classes present. `operators ≥ 3` measured independence
  of opinion, which the temporal-spread floor measures more directly on a one-team appliance:
  labels from three days cannot be one bad shift.
- **What did not change**: an admin switches; nothing activates itself.

## 412. Autonomy: four grades, attributed, explained, self-suspending, with a kill switch (v0.26.0)

- **Decision**: `engine/operate/autonomy.py`. Four grades, each its own switch (`grouping`,
  `naming`, `closing`, `severity`), all off until an admin turns one on. Every act writes an
  `autonomy_decision` row with the model that made it and its evidence (the schema refuses an
  empty explanation), and an audit event under the actor `model:<ref>`.
- **Self-suspension**: each act is judged later by what the operators did (a restructure after an
  accepted grouping, a rename after a model's name, an operator's severity, a stale-cleared alarm
  raising again). Below `agreement_floor` over the last `window` judged acts (at least
  `min_judged`), autonomy writes an all-off row set by `autonomy`, with the rate in the reason, and
  the bell says so. Only an admin turns it back on.
- **Kill switch**: `POST /api/autonomy/stop`, `editor+`, idempotent, in the top bar of every screen
  while any grade is on. Stopping is cheap to grant; starting is admin.
- **Never**: acts on the formula's situations (it has no probability), undoes an operator, or runs
  on the ingest path. The model's name goes in its own column, `situation.model_name` (0026):
  `operator_name` keeps exactly one writer, the rename route (`test_gesture_boundary`), the
  console shows operator, then model, then derived, and says which. This supersedes v0.16.0's
  "no model proposes a name" (#257) for the one case an admin opts into: a model's name above a
  grouping can lean on an operator's judgement of it, which is why naming is its own grade,
  attributed, and judged by the renames that follow.

## 413. Hyperparameter search in the product, without a library (v0.26.0)

- **Decision**: `engine/model/search.py` — random search (Bergstra & Bengio, JMLR 2012) over a
  bounded space, successive halving on validation log loss (Jamieson & Talwalkar, AISTATS 2016;
  the Hyperband bracket of Li et al., JMLR 2018), seeded (trial *k*'s parameters are a pure
  function of the seed), resumable (it continues from the trials it is handed), bounded (trials,
  rounds, wall clock), one record per trial. Importance is Spearman ρ² on the first rung — stated
  as such on screen, not fANOVA.
- **In the product**: Settings → Search sets the budget; `POST /api/search` starts, `/stop` stops.
  The fit runs in a **separate process** (spawn), so pure-Python arithmetic never holds the event
  loop's GIL; the maintenance tick moves rows in and trials out in short transactions. The result
  is a registered site model that decides nothing until judged `BETTER` and chosen (#405, #411).

## 414. Settings absorbs the Link scorer; Judge & promotion is chart-first (v0.26.0)

- **Settings** has four tabs: **Correlation** (what decides, the shipped model's provenance, site
  models, and the additive formula's editor — the old Link scorer screen, whose address still
  lands there), **Autonomy**, **Search**, **System** (v0.25.0's three classes).
- **Judge & promotion** leads with measurements: the shipped model on generated data (four
  headline quantities beside the formula's with intervals and n; precision–recall against its
  baseline rate; ROC; calibration with Murphy's decomposition; confusion at the threshold; the
  search's history, score × hyperparameter, importance, time × performance and train vs
  validation; one shape per feature; the ablation), then this site's labels (sufficiency, latest
  comparison, latest search), then the live monitor. Every chart names its dataset and n in its
  caption and generated, site and live data never share an axis. The v0.11.0 record is folded
  below, unchanged.
- **Hand-written SVG** (`ui/app/modelcharts.js`), as `charts.js`: geometry in a stretched viewBox,
  every label HTML, `Unmeasured` rather than zero. Mobile first: one column at 390 px.

## 415. Superseding "do not replace the formula with ML" (v0.26.0)

- **The position**: since v0.6.0 the additive formula decided and learned models were challengers
  that a gate might, one day, promote (#93, #184, #351, #354). No promotion ever happened (#184's
  own measurement), so every appliance ran a formula over three numbers.
- **Why it ends**: the leverage was never the estimator; it was what the estimator could see and
  how its links became situations (Part 0.3's measurement). A model trained before release on
  generated incidents, validated on families it never saw and shipped as checked data can decide
  from the first trap — the gate's question ("is this site's model better than what runs?") is
  still asked, of the site model, by #411.
- **What survives**: the formula, opt-in and reachable (#405); every explanation rule; the
  refusal of executable model files (#419).

## 416. Superseding "synthetic truth never enters the promotion path" (v0.26.0)

- **The position**: PREREGISTRATION-0.10.0 and #332 kept generated labels away from anything that
  could change what decides, because the only thing that could was the promotion gate over
  operator labels.
- **Why it ends**: the shipped model is trained on generated truth by design; that is the only way
  a model can act on day 0. The boundary moves to where it still protects something: **generated
  truth never enters a site judgement**. A site model is judged on this site's labels only; the
  generated benchmark is used for one thing — do no harm — and is labelled as generated wherever
  it appears.
- **Still enforced**: the lab cannot carry truth (#329), nothing under `src/` imports the lab or
  the generator (#332's AST guard, extended to `eval/synth`), and the console never puts generated
  and site numbers on one axis (#414).

## 417. Superseding "`INSUFFICIENT_EVIDENCE` is terminal within a release" (v0.26.0)

- **The position**: PREREGISTRATION-0.10.0 §6.2 — no later analysis in the same release may turn
  an `INSUFFICIENT_EVIDENCE` into another verdict, so a promotion could not be argued into being.
- **Why it ends**: it made sense for a release-scoped, pre-registered analysis over one frozen
  corpus. A site's labels grow every day, and an appliance that waited for the next release to ask
  again would never adapt. `INSUFFICIENT_EVIDENCE` is now terminal **for the labels it was
  computed on**: the next search, on more labels, asks again (#411).
- **What protects against arguing a verdict into being** now: the judgement is re-derived by the
  server on every switch request, never accepted from the client; the held-out part is the newest
  labels by time, so a search cannot choose its own test; every run and verdict is recorded.

## 418. Candidate recall, episode memory and grouping (v0.26.0)

- **Two-stage recall** (`correlate/retrieval.py`): besides the 120-second window, bounded rings
  over the last hour recall live alarms on the same element, under the same OID parent, and on
  learned neighbours. Recall reads no situation, so training pairs are independent of any
  decider. Every ring is a fixed-size deque; the union is capped.
- **Episode memory** (`correlate/episodes.py`): co-occurrence counted in separate *occasions*
  (alarms within 300 s, occasions separated by 1 800 s), for element pairs, class pairs and
  fault-item pairs; the current occasion is excluded from its own prior. "Join an existing
  situation or start a new one" is then a question about recurrence, not only about time.
- **Grouping** (`correlate/grouping.py`): greedy online correlation clustering (Bansal, Blum &
  Chawla 2004; Keuper et al. 2015) by mean log-odds evidence — join the best situation whose mean
  clears `join_bias`; merge two situations only when accumulated cross evidence averages above
  `merge_bias` over at least `merge_min_pairs` pairs. It replaces connected components, whose
  single-linkage chaining (Jain, Murty & Flynn 1999) merged every concurrent same-vendor incident.
  The biases are part of the model document, tuned on validation streams.
- **Features** (`correlate/features.py`): fifteen relations offered, each ablated (#409); none is
  an identifier and none derives from `incumbent_linked` (a guard enforces both). They reach a
  scorer as `LinkFeatures.vector`, an appended optional field; `CONTRACT_VERSION` stays `1.0`, as
  it did when v0.18.0 appended `same_oid_root`, because the version is inside every stored
  configuration's params hash and a bump would orphan the provenance of every one (F23).

## 419. The artifact is data, versioned, hashed, reproducible and bounded (v0.26.0)

- **Format**: `linkmodel.json` (`netcorenoc.gam/1`) — features by name, bin edges, per-bin
  scores, intercept, threshold, grouping biases. `gam.validate` checks exact keys, finite numbers,
  strictly increasing edges, only features this build serves, at most 64 bins a shape, at most 8
  interactions of at most 16 × 16 bins, every score within ±25 (no hard switch), and 256 KiB,
  before a scorer exists. No `pickle`, no `eval`, no import, no field that names
  code: a customer can replace the file, and this appliance holds credentials.
- **Manifest**: `linkmodel.manifest.json` — the document's SHA-256 (checked at load: integrity,
  not security), dataset digest, seed, commit, command, every trial, the ablation, the final fit's
  traces, every held-out number with its interval and n, the quality bar and its verdict, and the
  benchmark pairs. The console shows its provenance.
- **Reproducible**: `make train` from the same commit and seed writes a byte-identical document
  (a test re-fits with the same seed and compares hashes; a different seed changes it).

## 420. The first test reading missed the bar; grouping is now chosen under the bar; the test streams were redrawn (v0.26.0)

- **What happened**: the first `make train` of this release (commit `7868ec5`, dataset
  `1975d4aa68012de2`, grouping join 0.5 / merge 1.0 / 2 pairs, chosen as the fewest repair gestures
  with pooled split-bag no higher than the formula's) read the four test splits once and **missed
  7 of the bar's 70 checks**. By #409's rule it wrote no model. Model / formula on that reading:

  | where | F1 | over-merge | under-merge | split-bag | repair gestures |
  |---|---|---|---|---|---|
  | `test_iid` (32 streams, 4 628 incidents) | 0.903 / 0.885 | 0.063 / 0.027 | 0.095 / 0.134 | 0.298 / 0.249 | 0.341 / 0.453 |
  | `test_concurrency` (24, 2 846) | 0.901 / 0.836 | 0.068 / 0.036 | 0.105 / 0.125 | 0.231 / 0.295 | 0.407 / 0.455 |
  | `test_optical` (24, 3 032) | 0.959 / 0.953 | 0.071 / 0.031 | 0.081 / 0.122 | **0.336 / 0.151** | 0.279 / 0.443 |
  | `test_protocol` (24, 3 276) | 0.957 / 0.960 | 0.050 / 0.018 | 0.093 / 0.132 | **0.340 / 0.192** | 0.360 / 0.452 |
  | `dwdm_degradation` (122 incidents) | 0.494 / 0.201 | **0.697 / 0.451** | 0.770 / 0.861 | — | 3.147 / 3.934 |
  | `dwdm_line_cut` (146) | 0.640 / 0.243 | **0.644 / 0.479** | 0.384 / 0.870 | — | 1.657 / 3.199 |
  | `optical_protection` (141) | 0.724 / 0.759 | 0.440 / 0.397 | 0.007 / 0.007 | — | **0.539 / 0.298** |
  | `bgp_flap` (172) | 0.326 / 0.332 | **0.471 / 0.320** | 0.576 / 0.814 | — | 2.517 / 2.936 |
  | `ospf_flap` (191) | 0.411 / 0.304 | **0.398 / 0.278** | 0.544 / 0.791 | — | 2.178 / 2.686 |

  The model cost operators less repair work than the formula on every pooled split and on four of
  the five unseen families, and paid for it by merging more: concurrent incidents on the held-out
  splits (split-bag +0.18, +0.15 against +0.10 allowed), foreign alarms into unseen families'
  incidents (+0.12 … +0.25 against +0.10), and 1.8 × the formula's repair on `optical_protection`.
- **Diagnosed on validation only**: the per-family validation lines printed *before* the test was
  read already showed it — `olt_uplink_failure` over-merge 0.45 against the formula's 0.08,
  `ne_reboot` +0.20, `port_flapping` +0.16. Applied to validation, the bar's own checks failed
  **eleven** times on the chosen setting; the pooled numbers hid it because 2 254 of the 2 854
  validation incidents are single noise alarms. What contaminates an incident is mostly another
  real incident, for both deciders; the model's excess sits in a few families and in noise it
  absorbs (0.09 of noise alarms against 0.02). **The defect was the selection rule, not the bar**:
  a selection weaker than the acceptance selects what acceptance refuses.
- **Decision**: grouping is the fewest repair gestures among the settings that pass
  `report.check_bar` on validation — the bar's function, so selection and acceptance cannot drift
  apart (`train.tune_grouping`; `test_grouping_is_chosen_under_the_bar_itself`, injection 12). On
  the first run's validation streams that admits exactly one region of the old grid (join 2.0,
  merge 2.0), at 0.346 gestures per incident against the formula's 0.405. The grid now extends to
  join 3.0 so the choice is not clamped at its edge. **The bar is unchanged.**
- **The test streams were redrawn** (`dataset.TEST_DRAW = 2`, names `test_*-d2-*`): the shipped
  numbers are read from streams no decision has seen. Train and validation are the same streams.
- **What the redraw does not restore**, stated so nobody has to infer it: the knowledge that
  unseen families over-merge came from the first reading. The correction is generic (select under
  the acceptance criteria), was made and checked on validation alone, and changes no threshold —
  but the second reading is a second attempt, and should be weighed as one. Both readings are here.
- **Result of the second reading** (draw 2, commit `143cccb`, dataset `516e33c2024dbb8f`, grouping
  join 2.0 / merge 2.0 / 2 pairs): **missed 2 of 70 checks**, both on `test_concurrency` —
  under-merge +0.0012 against 0.0 allowed, repair work × 0.927 against × 0.90 required. Every
  held-out family passed. #421 records it and what followed.

## 421. The second reading missed on the one regime validation lacked; validation now covers every regime the bar checks; the third reading is the last (v0.26.0)

- **The second reading** (#420) — model / formula, fresh streams:

  | where | F1 | over-merge | under-merge | split-bag | repair gestures |
  |---|---|---|---|---|---|
  | `test_iid` (32 streams, 4 122 incidents) | 0.969 / 0.948 | 0.028 / 0.025 | 0.106 / 0.116 | 0.092 / 0.231 | 0.316 / 0.370 |
  | `test_concurrency` (24, 3 160) | 0.945 / 0.801 | 0.033 / 0.030 | **0.114 / 0.113** | 0.128 / 0.261 | **0.376 / 0.406** |
  | `test_optical` (24, 3 331) | 0.984 / 0.976 | 0.035 / 0.031 | 0.100 / 0.123 | 0.141 / 0.147 | 0.313 / 0.442 |
  | `test_protocol` (24, 3 209) | 0.979 / 0.892 | 0.029 / 0.020 | 0.132 / 0.145 | 0.144 / 0.193 | 0.445 / 0.497 |
  | `dwdm_degradation` (143 incidents) | 0.397 / 0.210 | 0.524 / 0.482 | 0.699 / 0.797 | — | 2.881 / 3.622 |
  | `dwdm_line_cut` (174) | 0.557 / 0.235 | 0.563 / 0.529 | 0.603 / 0.839 | — | 1.885 / 3.310 |
  | `optical_protection` (140) | 0.676 / 0.667 | 0.386 / 0.393 | 0.007 / 0.000 | — | 0.429 / 0.493 |
  | `bgp_flap` (194) | 0.393 / 0.304 | 0.402 / 0.433 | 0.629 / 0.706 | — | 2.459 / 2.845 |
  | `ospf_flap` (205) | 0.351 / 0.320 | 0.268 / 0.346 | 0.761 / 0.820 | — | 2.605 / 3.122 |

  The model did less repair work than the formula on every split and every unseen family. It
  missed on `test_concurrency` alone: one incident's worth of under-merge, and 7 % less repair
  where the bar asks for 10 %.
- **Why the selection could not see it**: the validation streams run at concurrency 0.1–0.4 and
  `test_concurrency` at 0.8. Choosing under the bar (#420) is only as good as the regimes
  validation holds, and it held none like that one.
- **Decision**: a validation split for every non-held-out regime the bar checks —
  `valid_concurrency` (12 streams at 0.8, training families, never a training row or a search
  loss) — and the grouping must pass the bar **on each validation split on its own**, as the bar
  reads each test split on its own; the per-family checks read every validation stream. If no
  setting passes, nothing ships and no test split is read (`tune_grouping` stops first). The bar
  is unchanged. The test streams are drawn a third time (`TEST_DRAW = 3`).
- **Committed before the run**: **the third reading is the last in this release.** If it misses,
  v0.26.0 ships no model: every appliance runs the additive formula by the fail-safe of #405 (the
  bell says the shipped model is not installed), the Judge screen says why, and HANDOFF.md says so
  on its first line. A fourth draw would turn "read once" into "read until it passes".
- **Result**: there was no third reading. With `valid_concurrency` in validation, **no grouping
  setting passes the bar on validation**, so `make train` stopped before reading any test split
  (commit `17590e3`, dataset `b7a7260ccf6e2fdc`); draw 3 is recorded and unread. #422 records what
  ships as a consequence.

## 422. v0.26.0 ships no model (v0.26.0)

- **Decision**: this build packages no `linkmodel.json`. Every appliance, new or upgraded, runs the
  additive formula by #405's fail-safe, and the bell says so in words every role may read: *"This
  build ships no model; one is packaged only when it passes its quality bar."* The decider mode
  stays `shipped`, so the first build that carries a passing model takes over on upgrade without an
  admin's action; an admin who chose `additive` keeps it. `make train` wrote nothing, as #409
  requires; `tests/test_shipped.py` holds the package to *a passing model or none*.
- **Why**: the model trained for this release did not pass its own quality bar — on test twice
  (#420: 7 of 70 checks; #421: 2 of 70), and then not on validation once validation covered every
  regime the bar reads (#421). On validation the frontier is two limits no grouping setting meets
  together: at lower join biases the harm limit on `olt_uplink_failure` over-merge (+0.102 …
  +0.153 against +0.10); at higher ones the requirement of × 0.90 repair work on the concurrency
  regime (× 0.91 … × 0.93 on `valid_concurrency`, × 0.927 on the second test reading).
- **What this leaves inert until a model ships**, said plainly: autonomy (it never acts on the
  formula's situations, #412), and site adaptation — a search refuses with *"no shipped model"*,
  because the shipped model is both the base a site model is judged against and the owner of the
  do-no-harm benchmark (#411). Everything else ships and runs: the generator and training pipeline,
  the `gam` kind and its validation, recall, episode memory, clustering, the clear hold (#410), the
  learner change (#406), the Settings and Judge screens (which say why there is no model).
- **And it fails the hand-labelled corpus, which no bar here reads**: with the second reading's
  candidate standing in for a shipped model, `make eval`'s corpus (generated by a different program,
  `eval/corpus_gen.py`, never used for training or selection) goes from aggregate pairwise F1
  1.000 to **0.388** and ARI 1.000 to 0.309: five of its eleven scenarios split every incident
  (`pon_dying_gasp` F1 0.064, `pon_pon_port_down` 0.596, `camera_nvr` 0.497, `chassis_card_fail`
  0.664, `decoy_varbinds` 0.838), while the two concurrent-incident scenarios are separated
  perfectly (`dual_incident_same_vendor` over-merge 1.000 → 0.000). Validation on the generator's
  own streams did not transfer to a corpus it did not generate — the strongest reason in this entry
  that nothing ships, and one the quality bar could not have caught.
- **Not decided here — the maintainer's call**: the binding requirement is one limit,
  `("repair_gestures", "splits", "ratio_max", 0.90)` — that the model do at least 10 % less repair
  work than the formula on *every* split. It is a benefit requirement, not a harm limit. At 1.00
  ("no more repair work than the formula on every split"), selection on validation admits settings,
  the cheapest in the grid being join 2.0 / merge 2.0 / 2 pairs, whose second reading (#421) did
  less repair work than the formula on every split and every unseen family. Changing the bar after
  two readings is exactly the decision #409 kept away from whoever trains the model, so it is not
  taken here. If the maintainer takes it: edit that one line in `eval/synth/train.py`, record why in
  this ledger, run `make train` — it reads the unread draw 3 once, and that result is final. **It
  would not be enough**: the model it would select is the candidate above, and `make eval`'s gate
  (pairwise F1, ARI) would refuse it. What the next release needs is a model that holds on a corpus
  it was not generated from; the recommendation is to add `eval/corpus`'s shape families (proxied
  PON storms, card failures behind a chassis, SNMPv1 cameras, decoy varbinds) to the generator
  and to make the eval gate part of `make train`'s bar.


## 423. Two loops: a fast one that groups, a slow one that judges (v0.27.0)

- **Context**: the maintainer asked for the architecture of OpenRAN's RAN Intelligent Controllers —
  a near-real-time loop and a non-real-time loop — with models competing, and for the process to be
  visible. Until now one decider ran, chosen by an admin, and nothing measured the others live.
- **Decision**: the appliance runs **two loops with one table row between them**.
  - **Fast loop** (the engine's batch, per activation): the **champion** scores the candidate
    pairs, grouping places the alarm, the lifecycle guard keeps confirmed work confirmed (#428),
    and every **challenger** scores a bounded sample of the same pairs in shadow
    (`engine/evaluation/league_shadow.py`: at most 12 pairs per activation, one activation in
    eight during a storm). No I/O beyond the batch's transaction; it never judges.
  - **Slow loop** (the maintenance cadence, every 60 ticks ≈ 5 minutes, and on the first tick):
    reads every label the site has produced, lets the judge re-rank the league (#425) in a worker
    thread with the store lock released, and when the champion changes writes an append-only
    `league_decision` row and a `league.decide` audit row. The fast loop picks the decision up at
    its reload point, never mid-batch.
- **Why one row**: the slow loop's cost is then independent of the fast loop's, and its reasoning is
  reviewable after the fact — the row carries the ranking, the latencies and the paired comparisons
  it was taken on.
- **Shadow agreement is observability, not evidence**: how often a challenger agrees with the
  champion says nothing about which is right. It is shown on the Judge screen and read by nothing
  that decides (the rule `CorrelationMonitor` has kept since v0.18.0).
- **Controls**: `tests/test_league.py::test_the_slow_loop_records_the_champion_and_the_fast_loop_runs_it`;
  `tests/test_architecture.py::test_the_engine_holds_no_proposal_or_league_logic` pays for the
  engine's six added lines (599 → 605).

## 424. The league: five model families over one feature vector, all data (v0.27.0)

- **Decision**: the package ships `engine/model/league/`: one document and one manifest per member,
  and a shared benchmark of generated test pairs.

  | kind | what it is | document |
  |---|---|---|
  | `gam` | explainable boosting (GA²M, #407) | `netcorenoc.gam/1` |
  | `boosted_trees` | Newton-boosted regression trees | `netcorenoc.trees/1` |
  | `random_forest` | bagged Gini trees, mean leaf log-odds | `netcorenoc.trees/1` |
  | `decision_tree` | one Gini tree, m-estimate leaves | `netcorenoc.trees/1` |
  | `logistic_regression` | L2 logistic regression, `log1p` on counts | `netcorenoc.linear/1` |

  All five read the same v2 feature vector, kept by the same ablation, trained on the same rows,
  tuned on the same validation streams, measured on the same test streams — so the league compares
  estimators, not inputs.
- **Data, never code (#405, kept)**: each document is JSON with exact keys, validated before a
  scorer exists. A trees document is refused for a child that does not point forward, a node with
  no parent or two, depth over 14, more than 2 047 nodes per tree or 120 000 in all, a leaf beyond
  ±25, a feature this build does not serve, or a threshold its logit cannot cross. The manifest's
  SHA-256 and declared kind are checked; a member that fails is refused **alone**, with its reason
  and no path.
- **Explanations stay exact**: a tree ensemble's per-feature contribution is the **interventional
  Shapley value against one reference pair** (the training median), computed exactly in time linear
  in the tree (the one-background-sample case of TreeSHAP, Lundberg et al. 2020). Checked against
  brute-force enumeration in `test_league.py`. The v0.14.0 tree kinds' 2^F enumeration could not
  scale past three features; this can, and it is built only for the links the correlator keeps.
- **Fitting is pure Python** (`trees_fit`, `trees_grow`, `linear_fit`): histogram splits with the
  sibling-subtraction trick, deterministic from the seed, no new runtime dependency.
- **Search**: every member goes through the same random search with successive halving
  (`eval/synth/tuning.py`), every trial recorded — the search charts on the Judge screen compare
  like with like.
- **The v0.14.0 kinds** (`tree`, `forest`, `gradient_boosting`, `logistic` over three features)
  and the promotion path built on them stay, unchanged, as the legacy record folded at the bottom
  of the Judge screen. Retiring them is a separate release's work.

## 425. The judge decides from day 0; the labelling floors and the formula are retired (v0.27.0)

- **Supersedes** #409's "an artifact that misses the bar is not written", #411's floors, #422, and
  the parts of #405 and #415 that made the formula an admin's choice.
- **Context**: v0.26.0 shipped no model, so the formula decided, and the Labelling screen told
  operators what a model needed *before it could decide* — 50 groupings marked wrong, 20 partly
  right, 30 incidents, 3 people. The maintainer: pre-trained models should compete from the first
  trap, the judge should pick the best, and the formula should be a thing of the past.
- **Decision — registered before any member of this release was trained**:
  1. **Day 0**: rank by the **mean pairwise F1 over five suites** — the four generated test splits
     (i.i.d., concurrency, held-out optical families, held-out protocol families) and the
     hand-labelled `eval/corpus` — each weighing the same; ties within 0.005 broken by fewer repair
     gestures; a member missing a suite ranks after every complete one. The first eligible member
     decides.
  2. **The fast loop's budget**: a member whose median scoring time on this appliance's benchmark
     pairs exceeds **150 µs per pair** is ineligible to be champion, and the table says so.
  3. **With site labels**: every label is out-of-sample for a pre-trained member. Per incident, the
     mean log-loss difference challenger − champion; a **95 % t-interval** on its mean. A challenger
     replaces the champion only when the **whole interval is below zero** (the best such one).
  4. **No count floor**. The t-interval is the evidence standard and it is stricter than any floor
     at small samples (12.7 standard errors wide at two incidents). Labels never gate a model; they
     only re-order the league.
  5. **A site-adapted model** (the in-product search's output, #413) joins the league and is compared
     **only on labels newer than its fit**.
  6. **An admin may pin** any member, with a reason; it is audited, and unpinning hands the choice
     back to the judge.
  7. **The formula is the fail-safe** — it runs only when no member can load, and the bell says so.
     The API refuses `additive` and `site` as modes with that reason; migration `0027` appends a
     `shipped` (league) row to any appliance whose newest setting named another mode.
- **A defect found on the way**: v0.26.0's site judge concatenated `labelled_pairs` and
  `gesture_positive_pairs` and read `verdict` and `feedback_id` off every row; gesture rows carry
  neither, so the first labelled `move` with a captured vector would have raised. `site_labels`
  now normalises the three label sources (verdicts, gestures, proposal rejections) into one shape.

## 426. The training data covers the corpus's storms; the bar becomes a scorecard (v0.27.0)

- **Context**: #422's measurement — the v0.26.0 candidate split five of the corpus's eleven
  scenarios. Diagnosed on `pon_dying_gasp` before any change: the model refused pairs of *different*
  trap types from **one proxy address** at bursts of hundreds of alarms (burst up to 1 050, beyond
  anything in training), so a storm of 1 051 traps from one OLT became dozens of situations.
- **Decision**:
  - two **training** families written from the phenomenon, not from the corpus files:
    `olt_power_failure` (a shelf loses power; the OLT reports LOS and dying gasp for most ONUs
    behind every PON, one or two trap types each, in 1–15 s — hundreds of traps from one address)
    and `chassis_card_cascade` (a line card fails; the chassis reports the card and 8–48 ports in
    seconds, from its own address);
  - a nuisance on every stream: some vendors' firmware stamps each trap with a **sequence number and
    an event time** — varbinds unique per trap that look like identifiers and are not;
  - the **quality bar is kept and recorded per member as a scorecard**; it no longer withholds a
    member. The judge ranks; the scorecard is on the Judge screen beside the ranking.
- **What this costs, said plainly**: the corpus is no longer fully independent of training for
  those phenomena — it was generated by a different program with its own parameters, and the
  generator now produces storms of the same *kind*. It remains the one suite no training stream
  came from, and it is one fifth of the judge's score rather than a gate.

## 427. The Judge screen: ten charts per model, and every model on one axis (v0.27.0)

- **Decision**: the Judge screen leads with who decides and why, the two loops in plain words, and
  the league table; then either **every model on shared axes** (performance, corpus F1,
  optimisation history, ROC, precision–recall, reliability, mean |residual|, training time ×
  performance, scoring cost) or **one model's ten charts**, in the maintainer's order:
  validation score × hyperparameter, train × validation curve, model performance, hyperparameter
  importance, optimisation history, confusion matrix, ROC / precision–recall, prediction vs actual,
  residual distribution, training time × performance.
- **Two of the ten are regression charts and these models are classifiers.** They are drawn in the
  form that means the same thing for a probability, and the captions say so: *prediction vs actual*
  is the **reliability curve**; the *residual* is ``y − p``, drawn as its distribution per true
  class (`report.residuals`, new in the manifest).
- **Overlays only where fair**: every model shares the training rows, the validation streams and
  the test pairs, so ROC, precision–recall, reliability and the search's best-so-far validation loss
  overlay. A hyperparameter's axis and the train × validation curve (rounds, trees, depth,
  iterations) do not, and stay per model.
- **Each block names its dataset** — generated, site or live — as since #414; one colour per model
  on every chart, and its name in every legend.

## 428. Pending: a model never grows a situation an operator confirmed (v0.27.0)

- **Context**: the maintainer saw traps added to situations already `open`. #382 made `open` mean
  *an operator accepts this grouping as something to work*, but the correlator kept growing it like
  a `new` one — confirmed work changed under the operator, on the model's opinion alone.
- **Decision**: a fourth state, `pending`, and one rule enforced in one place
  (`engine/operate/proposals.py`): **an `open` situation's membership changes only by an operator's
  act.** When the model would place an alarm — or fold a `new` situation — into an `open` one, it
  goes into a `pending` situation that **proposes** to join it (`proposed_into`, and the model's
  probability, `proposal_confidence`). Further alarms reuse the proposal. Two `open` situations are
  never merged by a model, and a pending bag only folds into one proposing the same target.
- **The answers**, `POST /api/situations/{sid}/proposal`, the merge's capability and scope:
  - **accept** — the operator's merge exactly: the bag joins its target, which stays `open`, and the
    cross pairs become **positive labels** through the path every merge already feeds;
  - **reject** — the bag becomes `new`, a situation of its own; its cross pairs become **negative
    labels** (`proposal_negative_pairs`), and the engine never proposes that bag to that target
    again (reloaded at start from `proposal_decision`).
  - Both write `proposal_decision` with the two bags as they stood, so each model's acceptance rate
    — the fast loop's report card — is a query, shown on the Judge screen.
- **Lapse**: a proposal whose target leaves `open` returns to `new` at the next maintenance pass.
  An operator who works a pending bag on its own terms (promote, split, move…) makes it `open`.
- **Schema**: migration `0027`, additive; `status` gains a value (no CHECK, as since `0001`);
  `LIVE` includes `pending`. On a schema without `0027` the guard proposes nothing and the engine
  behaves exactly as in v0.26.0 (`tests/test_upgrade.py`).

## 429. The corpus suite weighs every scenario the same; the league's first training (v0.27.0)

- **Context**: #425 ranks members by the mean pairwise F1 over five suites, the fifth being the
  hand-labelled `eval/corpus`, read from each manifest's `corpus.aggregate.pairwise_f1`. That
  aggregate is **pooled over pairs**, and `olt_storm`, `pon_dying_gasp` and `chassis_card_fail`
  hold almost all of them. The first member evaluated (the GAM) split the ten-alarm `fiber_cut`
  (F1 0.60), half-merged both `dual_incident` variants (0.83) and merged every `background_noise`
  alarm (0.00, over-merge 1.00), and still pooled to **1.000**. `make eval`'s gate reads the same
  pooled aggregate (`GATE_METRICS` against `current.json`'s `aggregate`), so it is blind to the
  same scenarios.
- **Decision**: the judge's corpus suite is the **mean of pairwise F1 over the corpus scenarios**,
  each weighing the same (`league_judge.corpus_score`). The Judge screen reads the judge's own suite
  numbers from `/api/judge` (`suites`), so the browser holds no second definition, and draws the
  corpus scenario by scenario.
- **When**: this was changed **after** the GAM's corpus numbers were read and **before** any other
  member's corpus numbers existed (their evaluations were still running). It is a correction of the
  measurement, not a re-choice of the winner; the order it produces is recorded below as it fell.
- **The judge's table** (`make train` at seed 2026 on dataset `34c08fafb036b1be`; documents in
  `engine/model/league/`; scores are pairwise F1, the corpus the mean over its eleven scenarios):

  | # | member | score | iid | concurrency | optical | protocol | corpus | repair/incident | bar |
  |---|---|---|---|---|---|---|---|---|---|
  | 1 | random forest | 0.946 | 0.962 | 0.946 | 0.974 | 0.994 | 0.854 | 0.352 | 68/70 |
  | 2 | logistic regression | 0.947 | 0.963 | 0.924 | 0.973 | 0.964 | 0.909 | 0.360 | 66/70 |
  | 3 | GAM | 0.948 | 0.963 | 0.968 | 0.972 | 0.993 | 0.842 | 0.374 | 64/70 |
  | 4 | boosted trees | 0.917 | 0.961 | 0.946 | 0.976 | 0.993 | 0.709 | 0.335 | 69/70 |
  | 5 | decision tree | 0.902 | 0.965 | 0.986 | 0.977 | 0.992 | 0.593 | 0.357 | 66/70 |

  The first three are within 0.002 of each other — inside `TIE` (0.005) — so #425's tie-break
  decides: the fewest repair gestures per incident on the generated splits. **The random forest is
  the champion on day 0**, and the reason it carries says so (`_why_first`). Every member beats the
  formula on every generated split (on `test_iid` the champion needs 0.344 repair gestures per
  incident against the formula's 0.403, 32 streams, 3 809 incidents), and none clears the whole
  quality bar: the champion misses `test_concurrency`'s repair ratio (0.903 against ≤ 0.90) and the
  held-out `optical_protection` family (1.42× the formula's repair work).
- **The corpus, scenario by scenario** (pairwise F1; the formula is `make eval` at v0.26.0):

  | scenario | formula | RF | LR | GAM | boosted | tree |
  |---|---|---|---|---|---|---|
  | `background_noise` | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
  | `camera_nvr` | 1.000 | 0.713 | 1.000 | 1.000 | 0.713 | 0.615 |
  | `decoy_varbinds` | 1.000 | 1.000 | 1.000 | 1.000 | 0.838 | 0.819 |
  | `dual_incident` | 1.000 | 1.000 | 1.000 | 0.833 | 0.727 | 0.353 |
  | `dual_incident_same_vendor` | 0.636 | 1.000 | 1.000 | 0.833 | 0.727 | 0.353 |
  | `fiber_cut` | 1.000 | 1.000 | 1.000 | 0.600 | 1.000 | 0.727 |
  | `pon_dying_gasp` | 1.000 | 1.000 | 1.000 | 1.000 | 0.109 | 0.109 |
  | `pon_pon_port_down` | 1.000 | 0.680 | 1.000 | 1.000 | 0.680 | 0.549 |
  | the other three | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

  #426's storm families did their job for the two additive models (the v0.26.0 candidate split five
  storms; the GAM and the logistic regression split none) and only partly for the trees.
  **Every member merges `background_noise`**: 24 traps from 24 elements, 4.7 s apart, four of each
  vendor's enterprise subtree — exactly the shape #426 taught as a proxied storm. The formula's
  vendor gate (F76) is what keeps them apart; no feature here distinguishes the two.
- **What `make eval` reads now**: the champion decides the replay. Against the formula it is worse
  on `background_noise` (1.000 → 0.000), `camera_nvr` (→ 0.713) and `pon_pon_port_down` (→ 0.680),
  better on `dual_incident_same_vendor` (0.636 → 1.000), and equal on the other seven. The baseline
  was re-cut with exactly that reason (`eval/baselines/REBASELINE-LOG.md`); the gate guards this
  behaviour from here, per scenario. The pooled aggregate alone would have moved by 0.013.
- **Consequences**: the registered rule picked a member that is not the best on the hand-labelled
  corpus — the logistic regression is (0.909, failing only `background_noise`), tied within 0.001
  on the score. That is the rule working as registered, not a reason to re-register it after the
  fact; a maintainer who trusts the corpus over the generated suites has the tool for it: **pin the
  logistic regression** in Settings → Models, with that reason (audited). Site labels re-order the
  league in the slow loop either way. Not done here: a feature that separates a proxied storm from
  same-vendor background noise (the next training data question), and re-training after it.
- **Reproducing**: `make train-verify` re-evaluates every packaged member. Re-recording with this
  release's final code gives a different digest (the engine's sources changed after the recording);
  six streams re-recorded across train, valid and three test splits came back content-identical,
  so the published numbers are the code's. The provenance `seconds` is the resumed run's (a
  container restart interrupted the first); search and fit times are per member in each manifest.

## 430. A model's link is explained on the wire: names once, contributions per link (v0.27.0)

- **Context**: `0026` added `link.terms`, a trained model's whole explanation (basis, base value,
  threshold, `[name, value, contribution]` per term), and the engine writes it on every link a
  model decides. **No route read it.** `/api/situations/{sid}` served the three formula columns
  (`term_t`, `term_a`, `term_e`), which for a model hold only the one term whose name matches
  (`entity_affinity`) — so on the first build that packaged a model, every link the champion decided
  reached the console with terms that did not sum to its score. `tests/test_operation.py` found it,
  end to end over a real socket; nothing in-process could, because every in-process test ran on the
  formula. Principle 2 was broken on exactly the links the league now decides.
- **Decision** (`store/link_terms.py`): the detail route serves, per situation, `link_terms` — a
  table of term-name lists, each distinct list once — and, per model link, `basis`, `base`,
  `threshold`, `names` (an index into the table) and `phi` (the contributions, six decimals). The
  contract per link is principle 2 per basis: **`base + Σ phi = score`** for a model, the three
  columns for the formula. F145's measurement is why the names are not repeated per link.
- **The threshold the console measures against** is the decider's: the model's when a model decided
  every link (scores are log-odds; `score_scale: "logit"`), the formula's when none did, and *not
  reported* when they are mixed — a margin against the wrong line would be a confident wrong number.
  The console reads a model's margin in probability, so "thin / fair / wide" keep their meaning.
- **The console** names each feature (`why.js::FEATURE_LABEL`), shows the four largest
  contributions per link by magnitude with their sign (a negative term is hatched, not only
  coloured), and keeps every term in the tooltip and in the per-term means.
- **Guards**: `tests/test_link_terms.py` (unit, HTTP and DOM; the HTTP and DOM tests are red with
  the column unread or the console ignoring it), and `test_operation` now checks the contract per
  basis.

## 431. A repeated raise is a new occurrence when its situation is gone or it went silent (v0.28.0)

- **Context**: one `alarm` row is one fingerprint, shared by every occurrence, and a raise of an
  *active* alarm was always a repeat: `count + 1` and nothing else (`_process` returned before
  correlation). Driven through the real engine (`tests/test_occurrences.py`): an alarm whose
  situation an operator **closed** kept reporting into the resolved situation — active, and in no
  live view; and an OTM2 service mismatch whose **clear was lost** and that came back three hours
  later stayed in the old situation, untouched, with no new one opened.
- **Decision** (`engine/operate/occurrence.py::rearm`, one call in `_process`): a repeat is a **new
  occurrence**, correlated as an activation, when (1) no live situation holds the alarm, or (2) it
  was silent longer than `NETCORENOC_REARM_S` (3600 s, the idle window; 0 disables) **and** it is
  the only member of its situation still active. In (2) the old situation resolves as `idle` with an
  `idle_close` event naming the alarm (no training row; the console explains it). A situation with
  another active member is a live incident and keeps the repeat: concluding it would repeat
  #274's defect for the other member. A flap-suppressed fingerprint is never re-armed.
- **Not done**: a new resolution value (`0014`'s `CHECK` would need a rebuild of `situation`);
  `idle` is widened instead, from "empty bag" to "nothing arrived for the window".

## 432. X.733 `cleared` is a clear, and a severity word is never an instance (v0.28.0)

- **Context**: equipment that sends one OID for raise and clear says which in the severity word.
  The engine learned that only after two whole cycles on one (device, instance), so the first
  `cleared` of every such alarm was a repeat: the alarm stayed active with severity `cleared` and
  held its situation for good; a `cleared` with no raise created such an alarm. Worse, a vendor
  that sends the severity *first* gave raise and clear the instances `major` and `cleared`.
- **Decision**: a trap whose placed severity is `cleared` is handled as a state clear of the same
  (device, class, instance), in the engine and in the maintenance ledger (`Placement.clears`); the
  instance heuristic skips X.733 words (`receiver._instance_of`). Reading the standard's word is the
  act #365 already performs; no corpus scenario's instance changes (`make eval` hash unchanged).
- **The lab's CI check leaned on the defect**: `largest situation >= 10` was met by 9 fault alarms
  plus 7 repair `cleared` notifications grouped as alarms (measured on `168ac7c`: 11 such rows).
  It now asserts that no clear is grouped and that each host's cut alarms are in one situation —
  the storm's grouping is identical before and after (9 and 5).
- **Known limit**: a vendor that sends a *description* first still gets it as the instance, so two
  ports with the same alarm text share one row until entity promotion learns the port. Skipping
  prose was measured riskier: the next varbind is often a per-trap sequence number.

## 433. Notifications with no clear end on silence; an intermittent fault is held (v0.28.0)

- **Context**: `coldStart`, `warmStart`, `authenticationFailure`, `entConfigChange`,
  `upsTrapOnBattery` (resent each minute while on battery) and `upsTrapTestCompleted` define no
  clear, so their alarms stayed active and every reboot left a `new` situation for good. And a port
  bouncing every ten minutes opened one situation per bounce — the #410 hold had always expired.
- **Decision** (`occurrence.settled`, replacing the clear-hold query in the sweep): alarms of the
  bundled, cited `known_oids.OCCURRENCE_NOTIFICATIONS` end after `CLEAR_HOLD_S` of silence and leave
  the window like a received clear; all other classes keep #274's rule. A cleared situation holding
  a fingerprint with three activations in the flap detector's hour (its second bounce) stays live
  until that is no longer true, so later bounces rejoin it. A single bounce keeps #410's hold. The
  flap memory is in process: after a restart the ordinary hold applies.

## 434. The perimeter bounds what an unauthenticated client can make it hold (v0.28.0)

- **Context**: the login throttle and the HTTP rate limiter both `clear()`ed their whole table past
  4 096 keys, so throwaway usernames or addresses (rotating IPv6) reset the backoff on the account
  under attack. And every JSON route read its whole body before validating it, including
  `POST /api/login`: a few multi-hundred-MiB posts reached the 512 MiB container limit.
- **Decision**: the throttle forgets entries below the lockout threshold or long expired first, then
  the soonest-ending locks; the limiter forgets the fullest buckets first (`tests/test_auth.py`).
  `api/body_limit.py` refuses any body over 1 MiB with 413 before a route reads it, inside the
  perimeter so the answer carries its headers (`tests/test_body_limit.py`).

## 435. The host recovers an account and takes a backup; the server refuses arguments (v0.28.0)

- **Context**, from a novice and a team deploying from the README: no way back for an only admin who
  forgot a password; no documented backup (`cp` of a WAL database mid-write is not one); `audit
  verify` on a mistyped `NETCORENOC_DB` created an empty database and reported it OK;
  `python -m netcorenoc.main --help` started the server; and `NETCORENOC_TRAP_PORT` in `.env` was
  neither passed to the container nor mapped by `docker-compose.yml`.
- **Decision**: `python -m netcorenoc admin reset-password <user>` (one-time password, sessions
  revoked, audited — the trust boundary of #234) and `python -m netcorenoc backup <file>` (SQLite
  online backup, integrity-checked, never overwrites); every CLI command refuses a missing database;
  the server answers `--help`/`--version` and refuses other arguments; Compose passes and maps the
  trap port. The start-up log names the deciding model and the re-arm window.

## 436. A move of several alarms is one gesture; moving every member is a merge (v0.29.0)

- **Context**, from the field: an operator moved twenty alarms from a wrongly split situation into
  the right one. The console sent twenty single-alarm moves, each asserting *"this alarm does not
  belong with the rest"* against a rest that still held the alarms being moved with it — negative
  labels about pairs the operator had just kept together — wrote twenty history rows, left the
  source as an empty `(no members)` situation, and folded the decision bar so Confirm disappeared.
- **Decision**: `POST /api/situations/{sid}/move` takes `alarm_ids` (1–4 096) and writes ONE
  `situation_event` (`alarm_id` NULL, the set in `situation_event_moved`, migration 0028) and ONE
  `split` label: the moved set against the members it left; pairs inside the set are asserted
  neither way (#124's reading of a marked split). A move that would take every member is refused
  with 409 and the console sends the merge instead, so no empty situation is left. Only a verdict
  folds the decision bar; a restructure leaves Confirm offered. The history folds identical
  consecutive gestures within five minutes into one row.

## 437. The Overview reads steadily: fixed buckets, the peak per bucket, the work beside the host (v0.29.0)

- **Context**: every refresh re-cut the activity buckets at the instant it was asked and read one
  instant per bucket, so a burst between readings vanished and reappeared and the chart changed
  shape on each refresh — the Grafana quantisation artefact. *Is the appliance keeping up* drew only
  the host. Cards beside each other ended at different heights.
- **Decision**: buckets end on a multiple of their width; a bucket's value is the peak over eight
  sub-readings; *now* is the count at this instant. Two `host_sample` columns (migration 0028):
  `traps_per_s`, a difference of the receiver's own counter over the 30 s interval (NULL for the
  first interval, never a made-up zero), and `latency_ms`, the engine's batch p95 (a bucket's worst).
  Planned work is three counts and the next three windows; Top assets shows the same six rows as
  Situations; the severity card fills its row.

## 438. XGBoost and k-nearest neighbours join the league, written here (v0.29.0)

- **Context**: the maintainer asked for both, without external libraries, and for the search
  spaces to be reviewed against overfitting before a longer training.
- **Decision**: `xgboost` (`model/xgb_fit.py`) is the algorithm, not a rename of boosted trees:
  second-order statistics, split gain `G²/(H+λ)` after an L1 soft threshold, `min_child_weight`,
  bottom-up `gamma` pruning, `max_delta_step` before shrinkage, row and by-tree/level/node column
  sampling, histogram bins and early stopping on validation; it is served as a `trees/1` document
  with method `xgboost`, so its explanation is the trees' exact Shapley values. `knn`
  (`model/knn.py`, format `netcorenoc.knn/1`) standardises each kept feature, scales it by its
  importance (η², features under 2 % dropped), votes over class-separate weighted k-means++
  prototypes with smoothed rates, and takes *k* from a validation curve; its explanation is a
  deterministic permutation estimate labelled `shapley-sampled` — the one estimate in the project,
  and it says so. The search caps k-NN at 384 prototypes and XGBoost at 300 rounds (η ≥ 0.05) so
  each stays inside the 150 µs scoring budget with room for a slower appliance.
  Spaces were narrowed where v0.27.0's trials showed overfitting (learning rates ≤ 0.2–0.3,
  `min_leaf`/`min_hessian` floors, subsampling ≥ 0.5) and trials roughly doubled.

## 439. The training data has bad days, and the judge a sixth suite (v0.29.0)

- **Context**: the generator modelled ordinary days. An appliance meets cascading site outages,
  rolling upgrades, power flicker, chatter storms, intermittent optics, control-plane overload and
  HVAC failures, on a network that loses, delays and duplicates traps when it is busiest.
- **Decision**: seven adverse families (`eval/synth/adverse.py`) and a per-stream *bad-day* regime —
  twin incidents of the same family on disjoint elements, storm windows, noise that follows the
  working day, congestion loss and delay, slow relays and duplicates — drawn from its own generator,
  so intensity 0 leaves every other draw where it was. Adverse streams are in training and in two
  new splits, `valid_adverse` (tuning and grouping) and `test_adverse` (held out); the judge's
  offline score averages six suites. Training rows cap at 320 000, validation at 100 000.
- **The ablation keeps the formula's three relations** (`train.CORE_FEATURES`: `dt`, `same_ne`,
  `same_class`). The first full training on this data dropped `same_ne` with `entity_affinity` and
  `ne_episodes` — a drop-one ablation measures each against the others, so a group carrying one
  signal goes together — and every member split the corpus's `fiber_cut` and both `dual_incident`
  scenarios. A GAM refitted on the same rows with `same_ne` restored put every corpus scenario back
  at 1.0; the retrained league's validation log loss fell by about a third.
- **Result and its trade**: every member needs fewer repair gestures than the formula on every test
  split, adverse included. The judge's champion is the decision tree; on the hand-labelled corpus it
  merges the two concurrent incidents of `dual_incident_same_vendor` (pairwise F1 0.64), which GAM,
  random forest, logistic regression and k-NN keep apart. `make eval` is re-baselined with that
  reason; the slow loop replaces the champion when this site's labels say a challenger is better.

## 440. A window over six hours can be confirmed as it is created; a refused confirm says why (v0.29.0)

- **Context**, from the field: *"Pending confirmation · 16 h 52 min left · Confirm — clicking
  Confirm does nothing."* The window was long and started at once; the sweep expired it at its start
  (#370's safe failure), the list was stale, and the console's `act()` had no `catch`, so the 409 was
  thrown past it and nothing re-read the list.
- **Decision**: `confirm: true` on `POST /api/maintenance-windows` confirms in the creating
  transaction (status `scheduled`, or `active` if begun), audited as a separate confirm; refused
  with 403 for a service token or a role without `mw.confirm`. A refused confirm is said on the row
  and the list re-read; the 409 for an expired window names it. The list re-reads every 30 s and a
  pending row counts down to its expiry. The patch band defaults to 60 s (was 600 s) in the form and
  the API. The form: zone as a value, start and duration presets, Back/Next at the card foot.

## 441. The Judge screen in three questions, and a brief judge for the Overview (v0.29.0)

- **Context**: *Who decides* was two paragraphs; *Learning and comparison* numbered every title,
  captioned every chart at length, and drew on linear axes curves that only differ on a log one
  (every ROC hugs the corner; search losses and training seconds span decades).
- **Decision**: *Who decides* is the champion, its score and five icons with a line each. The
  comparison is grouped — how good, how honest, what it costs — with short titles, the legend once,
  a log false-positive axis on ROC, log axes for search loss, training time and scoring cost, and a
  score axis that starts above zero and says where. `GET /api/judge?brief=true` serves the Overview
  who decides, each member's ROC thinned to 40 points and the live shadow: a few KiB against ~240.

## 442. Alarms of one incident minutes apart: recall by name, time-spread data, `cross_ref` kept (v0.29.0)

- **Context**: a field review — *"the models were trained on cascading alarms, many alerts at once;
  the most common situation is one incident whose alarms arrive at different times"*, with a
  twenty-trap DWDM fibre cut (degradation, break, services, protection, repair) as its example. The
  analysis of the v0.29.0 training set (`docs/correlation.md`, *Alarms at different times*):
  92 % of the positive training mass was pairs under ten seconds apart; per time-gap band, the
  univariate information of every feature (SelectKBest's ANOVA F and mutual information, written
  here) collapsed past a minute, leaving `same_ne`/`entity_affinity` (ρ 0.97, one signal) and
  nothing that relates two elements; every member grouped 33-41 % of an incident's alarm pairs one
  to thirty minutes apart and 20-27 % beyond; and of the alarms whose incident's last alarm was one
  to thirty minutes earlier, 18-26 % could reach none of its open alarms through recall, 10-14 %
  were scored no by the model, 21 % (beyond five minutes) found their situation already closed.
- **Decision**:
  - **Recall by name** (`retrieval.py`): two more bounded rings — the traps that name this
    element's management address, and the element each address this trap names — so a far end ten
    minutes later is scored from the first trap on. Per activation at most `(1 + 4) × 8` more reads.
  - **Time-spread data** (`eval/synth/spread.py`): five training families whose alarms arrive
    minutes to an hour apart (a staged link failure — the review's script on a routed link —, a slow
    card failure, a degrading PON feeder, an upstream loss with protocol timers, a staged power
    failure), a regime that stretches some incidents and places isolated alerts on the very elements
    an incident touches, far-end addresses in the traps of half the vendors, and three splits
    (`train_spread` 48, `valid_spread` 16, `test_spread` 32). The judge averages **seven** suites.
  - **Weight per activation, kept**: the league was trained twice on the same rows — once with the
    weight balanced over time-gap bands (`train.balance_gaps`: each band's share to its square
    root, in training and in the validation loss), once without. On the validation streams the
    balanced league grouped a few more of the far pairs, but cost bursts (0-10 s pairs grouped
    0.93-0.96 against 0.97-0.98) and repair gestures on every validation split for five of seven
    members; the unbalanced one had the fewest gestures of the two (and of the first round's
    league) on every split for gradient-boosted trees, XGBoost and the random forest. It ships;
    `--weights balanced` reproduces the other.
  - `cross_ref` joins the features the ablation always keeps (recall now proposes by it), and the
    corpus gains the review's fibre cut at its script's pace and ten times slower, among isolated
    alerts.
  - A focused round: half the trials, the grouping grid trimmed to the region every earlier member
    chose from (42 settings), test draw 5.
- **Measured and not done**: the balanced weight (above), capping each incident's weight (worse on
  both counts), two models
  either side of a minute (better row log loss, worse grouping), and taking the join evidence over a
  situation's strongest pairs instead of all of them (fewer repair gestures, but concurrent
  incidents merged more: pairwise F1 on `valid_concurrency` 0.82 → 0.70 at one pair). The
  five-minute clear hold (#410) is unchanged: a situation whose every alarm cleared is resolved, and
  reopening it for a later alarm is a product decision, not a model's.
- **Result** (dataset `e217e9d43cde21ad`, numbers in `CHANGELOG.md`): on the same test streams the
  league groups more of an incident's far pairs than the first round's — the tree ensembles most
  (random forest 48 % → 60 % one to five minutes apart, 17 % → 36 % five to thirty, repair gestures
  1.21 → 1.08 per incident) — while logistic regression and the GAM stay level. The judge's
  champion is logistic regression, level with the first round's champion on that traffic (gestures
  1.19 both) and better on the corpus: `dual_incident_same_vendor` back at 1.0, the review's DWDM
  fibre cut at 0.94 at its pace and 0.39 ten times slower. **The trade**: `background_noise` falls
  from 1.0 to 0.0 — twelve devices each sending two traps a minute apart under one vendor subtree,
  labelled unrelated, now grouped per device, which is the behaviour this round was asked for.
  `make eval` is re-baselined with that reason. Gradient-boosted trees early-stopped at 500 rounds,
  over the latency budget: it scores in shadow and never decides.

## 443. The admin role is never narrowed; an admin token still is (v0.30.0, supersedes #64)

- **Context**, from the field: an admin unchecked capabilities on the admin role and the console
  broke. #64's recovery set (`rbac.*`, `scope.*`, `self.read`) held at the API and failed where it
  mattered: People & access needs `users.manage`, so the screen the repair lives on disappeared, and
  Settings, the Overview and live updates went with the rest. And a narrowed admin *token* kept
  `rbac.write`, so it could widen itself — narrowing it protected nothing.
- **Decision**: `rbac.FIXED_ROLES = {"admin"}`. A person with the admin role resolves to the whole
  admin ceiling whatever the stored policy says (an entry for the role or for an admin person is
  inert), and both write routes refuse to store one with the reason. A service token of the admin
  role is narrowed like any program, with no set unioned back. The console draws a fixed role's
  grid as a fact, from `fixed_roles` on `GET /api/rbac`. To give a person less, give them editor.

## 444. Settings → SNMP: versions, communities and SNMPv3 users, live (v0.30.0)

- **Decision**: the receiver takes an immutable `SnmpPolicy` (`ingest/snmpconf.py`) it swaps by
  attribute assignment — no lock on the datagram path. Default: v1 and v2c, any community (the
  zero-configuration promise, unchanged). An admin may switch versions off, accept only listed
  communities (stored as the HMAC the receiver already computes, F4) and add SNMPv3 users: USM
  (`ingest/usm.py`) with HMAC-MD5/SHA/SHA-2, DES, 3DES and AES-128/192/256 (Blumenthal and Cisco's
  Reeder), keys localized to each sender's engine ID and cached (bounded), so one user works for
  every device unless pinned to an engine. RFC 3414 replay protection is on, with a switch.
  Passphrases are stored as RFC 3414 master keys. Every refusal is a quarantine reason.
- **Privacy needs `cryptography`**: the standard library has no cipher, and writing AES here would
  be writing crypto. It is the optional `snmpv3` extra — the core stays five dependencies, the
  Docker image and the Nix package include it, and without it an encrypted trap is quarantined as
  `v3-privacy-unavailable`, never dropped. A stored policy with problems refuses to start (F69).

## 445. Recovery by email, through an SMTP server an admin configures (v0.30.0)

- **Decision**: Settings → Email configures SMTP with provider presets (Gmail, Microsoft 365,
  Yahoo, iCloud, Zoho, SendGrid, Amazon SES, Mailgun) and every Zabbix-like field for a custom
  server; `smtplib` only, run in a thread. A person's recovery address is `user.email` (migration
  0029), set by themselves or an admin. `POST /api/password-reset` answers one sentence whatever it
  is given and sends from a background task (no oracle, no timing); the link carries 256 random
  bits stored as SHA-256, lives 30 minutes, works once, is superseded by the next, and points at the
  configured console address — never the request's Host header (reset poisoning). Requests are
  bounded per address and per account; a reset revokes every session.
- **The SMTP password is stored in the database** because the appliance must present it; it is
  never returned, logged or audited, and `NETCORENOC_SMTP_PASSWORD` keeps it out of the file.

## 446. A sign-in screen over the network, one bar height, and an API reference (v0.30.0)

- **Decision**: the sign-in card holds only what signing in needs, over a self-hosted artwork
  (`login-bg.svg`, drawn by `tools/login_art.py`; `img-src 'self'`). The two declarations it carried
  made the first-run card taller than a laptop: two-factor moved to Your account → Password, "cannot
  get in" became one line or the recovery link. The wordmark and the top bar share `--bar-h`, so
  their rules meet. Every route has a one-line reference entry (`api/reference.py`) written into the
  OpenAPI schema with its capability and scope read from the tables; Service tokens draws a
  searchable reference from it (`GET /api/reference`), narrowed to what a chosen role or token may
  call, and Visibility shows the common policies as complete documents.

## 447. Every trap is classified within the deadline of its own arrival, or counted (unreleased)

- **Decision**: the classification KPI is per trap. Each trap's clock runs from its own arrival —
  the kernel's receive stamp when the ingest process has one (#449), otherwise the read — to the
  commit of the batch that placed it, which is the instant every reader can see where it went.
  `engine/operate/deadline.py` keeps the latencies (p50/p95/p99, worst), and counts a trap that
  missed: classified late, lost to a rolled-back batch (F11), or dropped at a full queue.
  `NETCORENOC_CLASSIFY_DEADLINE_S` (default 60). `GET /api/stats` publishes it as
  `classification`, a miss is an operator warning, and `/readyz` reports not-ready while the
  oldest queued trap is already past its deadline.
- **The batch lock is held for `BATCH_BUDGET_S` (250 ms) at most**: a batch is committed in
  time-bounded slices, so the console and the API do not freeze behind a storm. Measured before:
  up to 8.6 s per 500-trap batch on an activation storm.
- **Reason**: the brief's KPI — a trap arriving 20 s after another still has its own minute — had
  no instrument. The one latency the appliance kept was a p95 of committed batches only, so a
  storm's losses and its per-trap waits were both invisible. What a storm costs a trap is the
  time it waits behind the traps that arrived before it; that is now what is measured.

## 448. The batch path pays per situation once per batch, and per pair only what it must (unreleased)

- **Decision**: the situation's derived name is refreshed once per touched situation per batch,
  before the commit (`operate/upkeep.py`), not on every join; the root's earliest-25 sample is kept
  incrementally rather than sorted per activation; an activation's links are one `executemany`
  (`store/batch_writes.py`); `features.vectors` builds an activation's pair vectors in one call,
  making each class- or element-level lookup once; the logistic regression's logit is one fused
  loop; `pick_root` inlines its two probabilities.
- **Exactness is the condition, and it is held**: `make eval` is byte-identical, and so is every
  row of `situation`, `situation_alarm`, `link`, `alarm` and `dataset_pair` on a mixed 6 000-trap
  stream through the old and the new engine. `tests/correlation/test_hot_path_exactness.py` pins
  each rewrite to the definition it replaced. Nothing reads `derived_name` on the batch path, and
  every reader takes `store.lock`, so a name refreshed before the commit is never seen stale.
- **Measured** (4 vCPU sandbox, champion `logistic_regression`): 107-110 -> 180-183 traps/s on an
  activation storm, 269 -> 338 on a mixed stream. `refresh_derived_name` alone had been 2.6 ms of
  every trap's 14.7 ms on a storm, growing with the situation.

## 449. Traps are received and decoded in a process of their own (unreleased; amends principle 6)

- **Decision**: `python -m netcorenoc.ingest.worker` runs the receiver — allowlist, SNMP policy,
  SNMPv3, parse, quarantine, the same `TrapReceiver` — on a socket the main process binds and
  hands down, and sends JSON batches back on a pipe; the main process validates every field
  (`ingest/process.py::decode`) before it builds an event, so the boundary carries data, never
  code. Allowlist and policy changes are forwarded as the stored document; a process that dies is
  restarted on the same socket with its counters carried over, and says so.
  `NETCORENOC_INGEST_PROCESSES=0` keeps the receiver in the main process.
- **Arrival is the kernel's**: on Linux the socket asks for `SO_TIMESTAMPNS`, so a trap that
  waited in the socket buffer during a burst is timed from when it arrived (#447). The socket asks
  for a 32 MiB buffer and warns at start-up when the host grants less (`net.core.rmem_max`).
- **Principle 6 amended**: one runtime identity is now one appliance, two processes, one SQLite
  file. The database still has one writer, one connection and one lock; only the wire moved.
- **Reason, measured**: decoding a v2c trap costs 538 µs, and in one process it was taken from the
  core that correlates. A 20 000-alarm storm sent at 5 000/s overflowed a 4 MiB socket buffer —
  4 032 traps dropped by the kernel, counted by no process — and with 32 MiB granted, none: every
  trap was received and classified (`tools/storm_check.py`).

## 450. Every accepted trap is spooled raw to disk before it is decoded or classified (unreleased)

- **Decision**: the ingest process does four things per datagram — read it, stamp its arrival,
  check the allowlist, append it **raw** to an append-only spool (`ingest/spool.py`: segments named
  by their first sequence number, CRC-32 per record, one `fdatasync` per group of up to 1 024) —
  and a decoder process (`ingest/decoder.py`, the same `TrapReceiver`) turns records into events
  when the engine's intake (`engine/operate/intake.py`) asks. The intake puts events on the
  engine's queue with `await queue.put` — backpressure, never a drop — and each batch writes the
  spool's **cursor** into `meta` in its own transaction, so the database and the cursor are one
  fact. A segment wholly behind the cursor is deleted only after a passive WAL checkpoint has made
  that cursor durable (`synchronous=NORMAL` can undo a commit on a power cut).
- **Failure modes, each with an outcome**: a storage error rolls the batch back and retries it with
  backoff (was: the batch was dropped, F11); an engine crash rewinds the intake to the cursor and
  replays what was in flight one record at a time, setting aside in `dead-letter.jsonl` the one the
  engine still cannot classify; a datagram that stops the decoder is quarantined by its metadata
  after a restart; a spool at `NETCORENOC_SPOOL_MAX_MB` or a refusing disk keeps traps in the
  receiver's memory, then counts them as dropped, warns, and makes `/readyz` not ready. A torn
  tail is cut at the writer's start, a corrupt record skipped (CRC), a second writer refused (lock).
- **Rollback rebuilds memory from the database**: the store's id caches are cleared and the
  engine's membership re-read, because a rolled-back batch had applied both as it went. Replays
  through a storage error and through an engine crash group exactly as an uninterrupted run
  (`tests/ingest/test_intake.py`).
- **Readiness is not the KPI**: `/readyz` no longer fails for a full queue or a late trap. Taking a
  UDP receiver out of rotation for being behind loses traps in front of it.
- **Industry precedent**: Zabbix's SNMP trapper reads a file `snmptrapd` appends to and keeps its
  offset in the database; Kafka keeps segments and a committed consumer offset.
- **Reason, measured** (`make storm`, 4 vCPU): with a receiver that decoded before spooling, 4 238 of
  a 20 000-trap storm at 5 000/s were dropped by the kernel into an 8 MiB buffer; spooling raw,
  none, and all 20 000 were classified. Before the spool a full queue, a restart or a crash lost
  whatever was in memory.

## 451. The classification KPI is a target and a limit an admin sets; it measures, never discards (unreleased)

- **Decision**: each trap's decision latency — from its own arrival (#447) to the commit that
  placed it — is counted against a **target** (default 60 s) and a **limit** (default 120 s), set
  by `NETCORENOC_KPI_TARGET_S` / `NETCORENOC_KPI_LIMIT_S` and overridden without a restart by an
  admin on Settings (`POST /api/config`, audited as `config.change`; `meta` row `config.kpi`). A
  trap past either is still classified. Past the limit it raises a warning; past the target it is a
  number on the Overview.
- **What is kept**: cumulative counts, p50/p95/p99 over the last 4 096, the worst, Zabbix's delay
  buckets (5 s, 10 s, 30 s, 1 min, 2 min, 5 min, 10 min, more), and per 30 s interval the classified
  count and rate, the p95 and worst latency, the counts past each threshold, the backlog's **peak**
  and the spool's size — `host_sample` columns (migration 0030), drawn by the Overview's trap
  pipeline for any range.
- **Reason**: the brief set one minute and recommended two; a single threshold could not say "late"
  apart from "failed". The queue chart it replaces sampled one instant every 30 s and drew a storm
  that came and went between two samples as zero.

## 452. PostgreSQL is the system of record; SQLite is an import source (unreleased)

- **Decision**: the store runs on **PostgreSQL 15 or newer** through `asyncpg`, which replaces
  `aiosqlite` — the runtime dependencies stay five (**principle 5 amended**: the driver changed, the
  count did not). One schema per appliance (`NETCORENOC_DB_SCHEMA`, default `netcorenoc`), whose
  privileges are revoked from PUBLIC; one writer connection under `store.lock`, as before; and a
  pool of read-only connections (`NETCORENOC_DB_READERS`, default 4) that console reads use through
  `store.reading()` without the lock, each in its own `REPEATABLE READ READ ONLY` snapshot.
  **Principle 6 amended**: one runtime identity is one appliance, its processes, and one database
  schema it holds an advisory lock on — a second appliance against the same schema is refused.
- **Schema `0031_postgresql.sql`, designed rather than transcribed**: instants are `timestamptz`
  (the driver maps them to the epoch seconds the code computes with; `audit_log.ts` alone stays
  `double precision`, because the hash chain covers the float's exact digits); flags `boolean`;
  addresses `inet`; varbinds `jsonb` with a GIN index; scores `double precision`; blobs `bytea`;
  closed vocabularies `text` with a CHECK; every `text` column `COLLATE "C"` (SQLite's byte order on
  any server). **Redundancy removed**: `device`, a row-for-row copy of `ne`, and the three
  `device_id` columns; two indexes that repeated a unique index's leading column; 24 trigger bodies
  that became one function. Hot rows get a fillfactor and an aggressive autovacuum (`alarm`, `edge`,
  `session`, `meta`).
- **Durability is the spool's, not an fsync per batch**: an engine batch commits with
  `synchronous_commit = off`; its traps stay in the spool until `store.checkpoint()` — a synchronous
  commit, which flushes the WAL through every earlier commit — says they are durable (#450). What
  SQLite's `synchronous=NORMAL` and the WAL checkpoint gave, said in PostgreSQL's terms. Every other
  write commits synchronously.
- **Behaviour PostgreSQL changes and the code now states**: an error aborts the whole transaction,
  so the three capture paths that degrade instead of failing run in a `SAVEPOINT`
  (`store.savepoint()`); a lost connection is re-established on the batch's rollback and the batch
  retried (`STORAGE_ERRORS`); every list that is returned or `LIMIT`ed has a complete `ORDER BY`.
- **Migrations**: forward-only SQL files, each applied in its own transaction under an advisory lock
  and recorded with a checksum in `schema_migrations`; numbering continues from SQLite's (31). The
  nineteen schema probes are gone: a PostgreSQL schema is at the release's version before the store
  runs.
- **From SQLite**: `python -m netcorenoc db import-sqlite <file>` copies a v0.30.0 database into an
  empty schema in one transaction with `COPY`, converting each value to its column's type, verifies
  every table's row count and the audit chain before committing, and audits itself (`db.import`).
  `NETCORENOC_DB` set at start is refused with that instruction, never silently ignored.
- **Deployment**: `docker compose up` brings a hardened PostgreSQL on an internal network with a
  password generated on first start into a volume only the two containers mount — nothing to type,
  nothing in `.env`. `docker-compose.supabase.yml` runs the appliance on Supabase (session pooler)
  or any managed PostgreSQL; `docker-compose.test.yml` and `tools/pgtemp.py` give the suite, `make
  eval` and the benchmarks throwaway databases.
- **Reason**: the assessment that preceded this (`docs/plans/pipeline-and-storage-assessment.md`
  §3.4): one connection and one lock shared by the engine and the console made every console read
  wait for the engine's batch, and SQLite offers no replication, no second process writing, and no
  time-series tooling. Measured before and after in `docs/plans/postgresql.md`.

## 453. A breach of the database hands over no secret, no password and no way to rewrite history (unreleased)

- **Decision — one key the database never sees** (`crosscutting/vault.py`): 32 random bytes in
  `NETCORENOC_SECRET_KEY_FILE` (default `<data dir>/secret.key`), created owner-only on the first
  start beside the spool; a file any user may read is refused. HKDF-SHA256 derives a subkey per use:
  - **sealed values** — AES-256-GCM, a fresh nonce per value, the column as associated data, the
    key's identifier in the token (`nc1:…`) so the wrong key says so. Sealed: a person's recovery
    email, display name and photo; the SMTP and SNMPv3 documents; the community HMAC key. A blind
    index (`app_user.email_index`, HMAC) serves the one lookup a sealed address needs;
  - **the password pepper** — HMAC of the password before scrypt (`scrypt-p1`), so a dump alone
    cannot test a guess. An unkeyed hash still signs in and is rewritten keyed;
  - **the audit seal** — HMAC of each new row's `entry_hash` (`audit_log.mac`). Once a row is sealed
    every later one must be, and the first id that had to be is anchored, sealed, in `meta`: an
    editor with the table's owner rights can no longer rewrite a row and recompute the chain.
  The key's identifier is recorded (`vault.kid`); a start with another key stops and says which.
  Plain values an earlier release wrote are sealed at start. **Principle 5 amended**: `cryptography`
  is a core dependency (six) — the standard library has no AEAD.
- **No one reads a password, an administrator included.** The store holds a keyed hash and no route
  returns it. `POST /api/users/{uid}/password-reset` replaces a password with a random one shown
  once, which must be changed at the next sign-in; the account's sessions and unused reset links
  end. Changing your own recovery address takes your current password, and a new address withdraws
  links sent to the old one. Audit rows say that a name or an address was set, never what it is.
- **The appliance's role owns nothing.** `0032_hardening.sql` and `store/privileges.py`: the schema
  owner (`NETCORENOC_DATABASE_OWNER_URL`, or `db migrate` run as it) migrates and grants; the runtime
  role gets `SELECT, INSERT, UPDATE, DELETE` and nothing on `schema_migrations` or the twelve
  append-only tables beyond reading and appending. TRUNCATE is refused by statement triggers even
  for the owner; the audit log is pruned only by `prune_audit_log`, `SECURITY DEFINER`, which
  refuses the last day. Compose runs `db-migrate` as `netcorenoc` and the appliance as
  `netcorenoc_app`; a one-off `db-import` service runs the SQLite import as the owner.
- **Escalation closed** (each with a test): a narrowed admin token may not create, promote to or
  take over (password, recovery address) an account whose role holds more than it does; the event
  stream ends when its session or token does; a scoped editor neither sees nor removes a maintenance
  window's targets outside their scope, nor moves or splits off members their scope hides;
  lengthening a confirmed window needs confirming again; CSRF applies to every mutation the cookie
  authenticates; the rate limit runs before a denial is audited; a 422 never repeats what was sent
  and a 500 carries the security headers; the SQLite import leaves sessions and reset links behind.
- **Database errors and leaks closed**: a failed maintenance pass rolls back and reloads memory;
  a writer that cannot re-take its instance lock after reconnecting stops; audit appends take an
  advisory lock, so the CLI cannot fork the chain; quarantined packets keep the hash and prefix of
  the community-blanked bytes; traffic counters are 64-bit; trigger functions pin `search_path`;
  slow-query logs omit bound values; a `?password=` in the URL is redacted and kept off `pg_dump`'s
  command line; a remote database without a verified certificate is a posture warning.
- **Measured and fixed in the same pass** (a year of synthetic history: 511k alarms, 2M pairs): the
  prunes as anti-joins (`NOT IN` rescanned two million pairs per candidate — 7.1 s under the lock,
  now 0.17 ms) with the resolved set as a subquery (a bound id list broke past 32 767 ids); the
  situation list counts members per listed row (290 ms → 24 ms, run every 2 s per console); the
  audit export streams pages from readers (it held the lock 7.6 s and 570 MiB); two indexes the
  activity views and situation history needed, two dropped that no query read.
- **Not changed, and why**: a bulk hand-clear writes one member snapshot per cleared alarm
  (`gestures.py`), N × M rows under the lock — a different event shape is a product decision, left
  to its owner. Usernames stay plain: they sign in and name the actor of every audit row.
- **Reason**: the audit the owner asked for after #452 — privilege escalation, database errors, and
  what a stolen database would give away — found the runtime role owning its schema, secrets in
  `meta` readable as text, an unkeyed audit chain and the escalations above.

## 454. Phase 2 begins: the console has two planes, the Broker and the NOC (unreleased)

- **Decision**: the product is split, in the console and in the tree, into the **Broker** (phase 1 —
  traps in, situations out, the models that decide, the inventory) and the **NOC** (phase 2 —
  working the situations that reach the operations centre, with people and AI agents). A segmented
  `Broker | NOC` switch sits in the top bar (`ui/app/plane.js`); a registry entry carries
  `plane: "noc"`, and the sidebar shows one plane's groups at a time. The plane is the route's, so a
  link lands in its plane and back crosses planes; the switch returns to the last screen seen in a
  plane, held in memory (no browser storage, F2). It narrows what is **offered**, never what is
  **authorised**: `router.resolve` reads no plane. A principal who can reach no NOC screen sees no
  switch. Server side the NOC is a seventh engine domain, `engine/noc/`, importing `crosscutting`
  and the store and nothing in the other six — the broker does not know it exists — with its routes
  in `api/routes/secrets.py` and `api/routes/noc_access.py` and its route map in
  `crosscutting/rbac/noc_map.py`, folded into `ROUTE_PERMISSIONS`/`ROUTE_SCOPE` by `route_map.py`.
- **Reason**: the owner opened phase 2 and asked for the distinction in the header first. The rule
  that kept phase 2 out of the tree (`architecture.md`, "no placeholder anywhere") is kept as it
  was meant: the NOC arrives as one group with one working screen, and nothing unbuilt is
  announced. Phase 2's first open question — where an action executes relative to the store lock —
  gets its first answer here: never on the ingest path, never holding `store.lock` across network
  I/O (`engine/noc/probe.py`).

## 455. Device credentials are sealed twice, under two keys and two ciphers, and bound to where they work (unreleased)

- **Decision** (`crosscutting/secretbox.py`): a credential's fields are JSON, encrypted with a fresh
  256-bit data key under **ChaCha20-Poly1305**; the data key is wrapped with **AES-256-GCM** under a
  subkey of a second key file, the **secrets key** (`NETCORENOC_SECRETS_KEY_FILE`, default
  `<data dir>/secrets.key`, created `0600`, a world-readable file refused); the whole envelope is
  sealed again with **AES-256-GCM** under a subkey of `secret.key` (`vault.Vault.wrap`). Both
  layers authenticate the credential's **binding** — reference, kind, host, port, protocol version,
  access level (`engine/noc/kinds.py::binding`) — so a row whose host is rewritten does not open,
  and changing any of them is a re-seal under step-up. Each key's identifier is in the token
  (`ncs1:…`), so the wrong key says so. Lists never select the sealed column. Keys in one directory
  are allowed and said (principle 1): the Secrets screen tells custodians to mount the secrets key
  elsewhere. The kinds (SSH password or key, SFTP, SNMP v1/v2c and v3, API token, SMTP, other)
  and four access levels (view only, diagnostic, operator, root) are one catalogue the form and the
  validation both read.
- **Reason**: the owner asked for "a sealed box, at least two layers, very strong" for root
  credentials of backbone equipment. Two independent keys mean a stolen database plus one key file
  opens nothing; two cipher families mean one primitive's failure is not enough; the binding closes
  the attack a database writer actually has — redirecting a password to their own host. No new
  dependency: `cryptography` is already core (#453).

## 456. Only custodians hold the vault, only people step up, and the second factor is a stated placeholder (unreleased)

- **Decision**: capabilities `secrets.read`, `secrets.write`, `secrets.reveal` (editor ceiling),
  `secrets.lease` (viewer ceiling) and `secrets.grants` (admin). **A capability is necessary and
  never sufficient**: every vault route also requires a *custodian* — a person signed in (never a
  token, whatever its role) who is an admin or an editor an admin named (`noc_grant`,
  `api/noc_gate.py`). Reading a secret, changing or deleting one, switching agents on, and naming a
  custodian or an agent take a **step-up** in the same request: username (must be the session's
  own), password, and an authenticator code (`crosscutting/stepup.py`). Switching agents off and
  withdrawing a grant never do — the off switch must always be reachable. A failed step-up is
  audited under the attempted act with `denied` and counts against the sign-in throttle. Creating
  a credential needs custody but no step-up, as the owner specified. The second factor answers
  `not-enrolled` until TOTP enrolment exists; the field is drawn disabled with the sentence why,
  and every audit row records the answer. Vault routes are `unscoped`: the custodian list is their
  boundary, not visibility scoping (`noc_map.py`). Ten audit actions, `noc.*`.
- **Reason**: "only admins and well-selected editors", "password and 2FA to view or modify", "the
  user who created, consulted, and the bot that used the token" in the log. Accepting any six digits
  would be a control that controls nothing, so the placeholder says what it is.

## 457. A credential's status light is its endpoint's, checked without opening the seal (unreleased)

- **Decision** (`engine/noc/health.py`, `engine/noc/probe.py`): green — the last check answered
  the protocol and so did every one of the last five; yellow — one of them did not (intermittent)
  or the answer took 2 s or more; red — the last check did not answer; grey — never checked, checks
  off, or a UDP kind (SNMP) that cannot be checked without the credential. A check connects and,
  for SSH/SFTP and SMTP, reads the greeting (`SSH-`, `220`); it sends nothing and never decrypts.
  A supervised loop checks monitored credentials every `NETCORENOC_NOC_CHECK_S` (300 s; 0 off),
  sixteen at once, 5 s each, reading on a reader and taking the lock only to record; a custodian
  can "Check now". Fifty checks are kept per credential.
- **Reason**: the owner's example — a host that lost its connection shows red; intermittence
  yellow. Proving the password itself means logging in with it, which is the executor's job and
  does not exist yet, so green is stated as "the endpoint answers", beside the light, not implied.

## 458. Agents get a signed, short, bound lease — never a secret (unreleased)

- **Decision** (`engine/noc/lease.py`, `api/routes/noc_access.py`): agent access is off per
  credential until a custodian switches it on (stepped up). A service token an admin named an
  *agent* may then ask for a lease: a JWT signed HS256 under a subkey of the secrets key, carrying
  the credential's id, reference and version, host, port, kind, access level, the agent's row
  identity, a random id, and 15 minutes of life (60 s–1 h). It carries no secret. The header is
  compared whole (no `none`, no algorithm confusion). The store keeps only a SHA-256 of the lease
  id; changing the credential, switching agents off or withdrawing the agent ends its leases.
  `POST /api/noc/leases/introspect` answers RFC 7662's question to the lease's own agent or a
  custodian (inactive is `200 {"active": false}` with a reason), and every active answer is audited
  as a **use**; at most twenty live leases per agent.
- **Reason**: "agents must never have the passwords, only tokens, like JWT". A lease bound to the
  agent's own bearer token is useless if copied out of a model's context; the secret stays on the
  appliance's side for the executor — the next step, `docs/plans/noc-phase2.md` — to use on the
  agent's behalf.

## 459. A situation the broker opens is a case the NOC works, in the same transaction (unreleased)

- **Decision** (`migrations/0034_noc_cases.sql`, `engine/noc/cases.py`, `engine/noc/case_ops.py`,
  `engine/noc/case_loop.py`, `api/routes/cases.py`): a trigger on `situation` gives every situation
  that becomes `open` a `noc_case` row in the transaction that opened it, so every path to `open`
  — promotion, feedback, a move, a merge, a split, a hand clear, autonomy, an operator's split —
  is covered and the broker's code is unchanged. A trap still belongs to one situation; a case is
  that situation, worked, keyed by its id. The case starts `new`; a supervised loop (every 5 s,
  off the ingest path) dispatches it to automated checks or to the **NOC queue**, takes a pending
  case back to the queue when its next update comes, resolves an untaken case whose situation
  resolved on its own (or merged), asks an owner to **validate** one that did, and closes a case
  resolved a day ago. Statuses are the handbook's super-states: queue, working, ten pending
  statuses (customer, carrier/fiber provider, scheduled maintenance, dispatch, device access,
  connectivity, vendor, site access, field tech, RCA), validate, resolved, closed. Leaving
  `working` for a pending status requires the complete **customer update** — title, description,
  executive summary, current analysis, NOC next step, customer next step, and a next update in the
  future. Taking is `cases.work` (editor); every other act is the owner's (`cases.manage`, admin,
  acts on any). Resolving needs a cause from a closed vocabulary and the solution; it closes the
  situation, and clears its alarms only when the resolver states they were verified clear on the
  device — then as the broker's own `manual_clear` gestures (`api/case_close.py`). Each act is one
  write transaction, one `noc.case.*` audit row, and an internal event in the feed. Retention keeps
  a situation that has a case. Each organization whose elements the situation touches may have its
  own executive summary; the case's is the default. Case routes are `scoped`, through the same
  predicate as the situation's.
- **Reason**: the owner asked for a Salesforce-like case on every situation that reaches `open`,
  with the five fields, an executive summary per company, a queue, pending statuses that wait for
  a next update, and the handbook's lifecycle. One trigger rather than a call on each path, because
  a path added later must not be able to forget the NOC.

## 460. The NOC is measured by two clocks per queue cycle, and a miss reports its overrun (unreleased)

- **Decision** (`engine/noc/kpi.py`, `noc_case_cycle`): every entry into the NOC queue — the
  situation opened, automation did not conclude, a person posted on a pending case, a next update
  came, an owner released it — is a cycle. Its **take** clock runs from entering the queue to the
  first take: critical 25 minutes, major 1 hour, minor (and below) 2 hours, the priority derived
  from the situation's severity when it enters. Past the target it keeps counting and reports the
  overrun. Its **document** clock runs from the take to a complete customer update: 30 minutes. A
  cycle that ends untaken is *withdrawn* and not charged. The handbook's update cadence (working:
  30 min / 2 h / 6 h, pending: 1 h / 3 h / 6 h) is shown beside a next update as advice, not
  enforced. `GET /api/noc/cases/kpis` sums a window: met, missed, late, median, total overrun, per
  priority.
- **Reason**: "Critical 25 minutes, Major 1 hour, Minor 2 hours to be taken… count how long it
  passes until taken", "half an hour to fill in the information". A maintenance window three days
  out is a legitimate next update, so the cadence advises rather than refuses.

## 461. A case feed post says who may read it; a person's post sends a pending case back (unreleased)

- **Decision** (`engine/noc/feed.py`, `noc_case_post`, `api/routes/case_feed.py`): posts are
  append-only (a trigger refuses edits and deletes). Visibility per post: `internal` — whoever
  holds `cases.work`, people and agents; `specified` — its author, the people it names, and
  `cases.manage`; `all` — everyone who may read the case. Posting is `cases.post` (viewer, the
  customer's side); a reader who cannot read `internal` cannot write it. **A person's post on a
  pending case returns it to the NOC queue** in the same transaction, unless they own it; an
  agent's post does not. The case's own history (taken, updated, set pending, requeued) is in the
  same stream as internal events. Below editor, every text — fields and posts — shows addresses as
  their network, matched by pattern, and people as "NOC engineer", "NOC agent" or "Operator".
- **Reason**: the owner's three visibilities, and "if an operator posts on the feed, the case must
  go back to the NOC queue". The handbook's own warning — internal text must never reach a
  customer — is why every post carries its visibility on screen.

## 462. The executor acts on a device for an agent, read only, with the host key pinned (unreleased)

- **Decision** (`engine/noc/executor.py`, `engine/noc/commands.py`, `api/routes/noc_exec.py`,
  migration `0035`): `POST /api/noc/exec` turns an agent's lease into one act on its device — a
  read-only SSH command (an exec channel, or an interactive session for CLIs that need one), an
  SNMP GET of up to twenty OIDs (v1/v2c or v3, through pysnmp), or a reachability check (ICMP through
  the system's `ping` when it may be used, else a TCP connection). The lease is checked by the one
  function introspection now uses too (`noc_gate.lease_state`). **The appliance opens the seal**; the
  answer carries the device's text, bounded to 64 KiB and marked `untrusted`, never the credential.
  **Read only, enforced twice**: a command must start with a read verb (`show`, `display`/`dis`,
  `get`; `ping` and `traceroute` need the diagnostic level), contain no `; | & > < \` $(` or control
  character, and no word that writes or escalates (`configure`, `commit`, `reload`, `clear`, `set`…).
  **The SSH host key is pinned on first use** and a different key later is refused; moving the
  credential to another host or port forgets it, and a custodian may forget it with a step-up after
  replacing a device. SSH is the optional `noc` extra (`asyncssh>=2.14.2`, past the Terrapin fix);
  the image installs it; without it SSH answers "unavailable". Every act is a `noc.exec` audit row
  (agent, credential, kind, a digest and the first characters of the command, outcome) and a lease
  use; naming a case posts the act and its answer to the case feed, `internal`.
- **Reason**: the owner chose asyncssh as an optional extra and read-only commands for agents and
  playbooks. A lease that only described a credential could not reach a device; this is where the
  secret is used without leaving the appliance, and where what a device says is fenced off from
  what a model might take as instructions.

## 463. Playbooks: troubleshooting trees agents write, run before the NOC is called (unreleased)

- **Decision** (`engine/noc/playbook.py`, `engine/noc/runbook.py`, `api/routes/playbooks.py`,
  migration `0035`): a playbook is a JSON tree — **data, never code**, validated whole when stored:
  known keys only, bounded sizes, every branch reaching a leaf, no cycle, nothing unreachable, and
  every SSH step read-only. A step does one thing (`reach`, `ssh`, `snmp_get`) or only decides, and
  branches on four fixed tests: did it work, does the answer contain a phrase (or not), is the
  number after a label above or below a value, is the element of a vendor. The only values put into
  a command, a test's phrase or a leaf's text are the element's address and the root alarm's entity,
  refused unless plain; a test naming one the situation lacks cannot decide, and the case is queued.
  Leaves end the case three ways: `resolve` (a cause, a solution, and `clear_alarms` when the tree
  verified the alarm is gone on the device), `pending` (a status, the customer update, the next
  update), or `queue`. A playbook matches on vendors, trap OID prefixes and severities. **A new case
  that a playbook matches goes to `auto` first**; the playbook loop walks it outside the lock, posts
  every step and the device's answer to the case feed, audits every device act (`noc.exec`) and the
  run (`noc.playbook.run`) under the playbook's name, and applies the leaf only while the case is
  still `auto` — a person who took it wins. A run past its `timeout_s` (30 s – 30 min), a failed
  one, one whose conclusion could not be applied, or one a restart interrupted sends the case to the
  NOC queue; its take clock starts there. A playbook is active as soon as it is stored; reading and
  writing them is `playbooks.*` (an admin's until #465 made it the agents' too). The credential a step uses is the vault's, for the element's address, with agent
  access switched on, at the least access level the command needs.
- **Reason**: the owner's design — after a case is resolved the agent writes a tree (ping, is it
  Ciena, is it SAOS 10, is the alarm still active on the device, then the port's power…) so the next
  similar case is handled without calling the NOC; and the owner's choice that playbooks are active
  at once, read only. Fixed tests on the device's text, never evaluated expressions, are what let an
  AI write a playbook without being able to write a program.

## 464. A case's priority and its clocks follow what the Broker shows (unreleased)

- **Decision** (`store/noc_cases.py`, `engine/noc/case_ops.py`, `engine/noc/kpi.py`, migration
  `0036`): a case is dispatched — and re-queued — at the worst severity the Broker shows for its
  situation: its own (autonomy's) and each active member's with the Broker's precedence (declared,
  the catalogue's rule, what the trap carried or was learned). While `priority_by` is NULL the case
  loop **raises** the priority when a worse alarm joins, never lowers it; a person or an agent that
  sets it owns it from then on. **The open, untaken cycle's take target follows the priority**:
  raised to critical after 30 minutes in the queue, a case is five minutes late, not on time for
  another ninety. A taken cycle keeps the priority it was taken under. A third clock, the handbook's
  **Time to Resolve/Restore** (Table 2: 4 h critical, 24 h major, 72 h minor), runs from the event
  to `validate` or `resolved` (`restored_at`, kept by a trigger on the status) and restarts if a
  case is taken back from `validate`.
- **Reason**: the owner's test: a link-down the Broker showed as critical opened a minor case — the
  case read `situation.severity`, which only autonomy writes, and was empty when the case opened —
  and raising it to critical left the take target at the minor's two hours. Raising only, never
  lowering, is so a clock is never relaxed after the fact.

## 465. The NOC's agents: an organization of AI agents, each with its own key (unreleased)

- **Decision** (`engine/noc/agents.py`, `store/noc_agents.py`, `api/routes/agents.py`,
  `api/agent_hire.py`, migration `0037`): Paperclip's "company" is the NOC. An agent has a name, a
  role (head, supervisor, project manager, engineer, specialist, analyst), a title, an icon, a tier
  (1-4), a manager (`reports_to`; none means the NOC team — the people — at the top), what it is
  good at, its instructions, its adapter and its limits (heartbeat, escalation time, run time,
  monthly budget). The organization is a forest: a manager below the agent is refused as a loop;
  terminating one moves its reports up. **Its identity is a service token**, role `editor`, named as
  the agent so every act is recorded under its name, granted `agent` (the grant that lets it lease
  and use credentials). The key is shown once to the admin when the agent runs elsewhere; for the
  `claude` adapter the appliance keeps it sealed and never shows it; a `webhook` agent also gets a
  signing key, shown once and kept sealed. A new key retires the old token (revoked, leases ended).
  **A paused agent's key opens nothing** until a person resumes it — a kill switch that left the
  agent free to act would not be one. Capabilities: `agents.read` and `agents.run` (wake, pause,
  resume — a caller that is an agent only on the agents below it) are the NOC's, `agents.manage`
  (hire, change, terminate, key) an admin's. `playbooks.*` becomes `editor`, and writing or
  switching on a playbook also needs the agent grant or `secrets.grants` — a playbook uses
  credentials the way a lease does.
- **Reason**: the owner's design (Paperclip): a NOC organization with supervisors, project managers
  and engineers, each agent with its own page; the owner's choices that the organization holds only
  agents, with the people at the top, and that agents are run both elsewhere and by the appliance.
  An agent is a caller like any other, so nothing about it needs a second authorization path.

## 466. The MCP server: every tool is a route, called with the caller's own key (unreleased)

- **Decision** (`api/routes/mcp.py`, `api/mcp.py`, `api/mcp_tools.py`, `api/asgi_call.py`): `POST
  /api/mcp` speaks the Model Context Protocol over Streamable HTTP, **stateless** — one JSON-RPC
  message per POST answered in JSON, no session — at the handshake revisions 2024-11-05 to
  2025-11-25: `initialize`, `ping`, `tools/list`, `tools/call`, `prompts/list`, `prompts/get`
  (`noc_agent`: the agent's instructions, then the NOC's rules). Anything else is "method not
  found", which makes a newer client fall back to the handshake. **A tool is a route with a
  different envelope**: thirty-three routes an agent works through, each called in process through
  the ASGI application with the caller's own credentials — the perimeter, RBAC, scope, the write
  transaction and the audit row are the route's, and nothing is reimplemented. Each tool's input
  schema is the route's own (path, query and body, from the OpenAPI document, `$ref`s inlined), its
  description the handler's docstring, and `tools/list` shows a caller only the tools its
  capabilities reach. A refusal is a tool result with `isError` and the route's sentence; a device's
  output is said, beside it, to be data. A cross-site `Origin` is refused. Each call an agent makes
  is a step of its run — the one it was woken for, or one of its own that ends after five quiet
  minutes — with its arguments shown without leases, tokens, keys or passwords. Tested against the
  official MCP SDK over real HTTP.
- **Reason**: `docs/plans/noc-phase2.md` §3 proposed exactly this, and the owner made the MCP server
  this round's priority. In process rather than a separate server means one authorization, one
  audit, one place a tool can be wrong.

## 467. Routing and the climb, and how an agent is woken (unreleased)

- **Decision** (`engine/noc/agent_loop.py`, `engine/noc/routing.py`, `engine/noc/webhook.py`,
  `api/agent_runtime.py`, `api/routes/case_agents.py`): a queued case with no agent goes to the
  **entry agent** with the fewest live cases, at Tier 1; it is routed, not taken — the take clock
  runs until the agent takes it. A case not concluded within its agent's escalation time **climbs**
  to the nearest working manager at the next tier (the handbook's With NOC Tier 2-4; Table 4.1:
  every 30 minutes for critical, Tier 4 by the 90th minute; major every hour, minor every two), and
  past the top to the NOC team — a case an agent had taken goes back to the queue for a person, a
  new cycle (`escalated`). A case a person took does not climb. A person routes a case nobody has or
  their own (`cases.manage` any); an agent delegates only its own cases, only to agents below it,
  and escalates its own. **How an agent is woken**: `webhook` — a POST signed with HMAC-SHA256 over
  the timestamp and the body (`X-NetCoreNOC-Signature`), carrying why, the case and where to work,
  never a credential; the run stays open until the agent reports it finished (`POST
  /api/noc/runs/{id}/finish`) or its time runs out. `claude` — the appliance runs the agent through
  the Anthropic API with the official SDK (the optional `agents` extra): the agent's instructions
  and the NOC's rules as the system prompt, its MCP tools as tools, each called in process with its
  own key; `claude-opus-5-5` by default, adaptive thinking at the agent's effort, the server-side
  refusal fallback on, the prompt cached; the API key is a vault credential a custodian let agents
  use; the run records each step, its summary and its cost, and the agent is paused when its monthly
  budget is spent. `external` — never woken. Heartbeats wake idle agents on a timer; wake-ups for an
  agent already queued are merged; a run past its limit ends `timed_out`.
- **Reason**: the owner's choices: both adapters, and routing with escalation through the hierarchy;
  the handbook's escalation reminders are what the hierarchy is for. A signed wake-up that carries
  no credential lets an agent anywhere be woken without the appliance ever sending a key.

## 468. The NOC plane, redrawn: Paperclip's organization, Salesforce's case record (unreleased)

- **Decision** (`ui/app/sidebar.js`, `ui/app/roster.js`, `ui/app/views/agents.js`,
  `ui/app/views/org.js`, `ui/app/views/parts/agent*.js`, `ui/app/views/parts/case*.js`,
  `ui/app/views/parts/nocui.js`): the NOC plane's sidebar reads like Paperclip's company — **Work**
  (Cases, KPIs, Playbooks), **Agents** (All agents, then each agent by name, in the order of the
  organization, with its state and its open cases) and **NOC** (Organization, Secrets). The agents
  are extras the shell hands the sidebar from one roster read while the NOC plane is shown and the
  principal holds `agents.read`; they join the same roving tab stop as the views. **Agents**: one
  line per agent — its mark on its role's tile, name and title, role and tier, state, open cases,
  last run, the month's spend against its budget — filtered by state; hiring (admin) is a form in
  five parts, and an agent run elsewhere is shown its key once with the MCP client configuration
  (the key read from the environment, never written in the file). **One agent's page**: a header
  with its state and acts (assign a case, run now, pause/resume), then Overview (its latest run;
  runs per day, how many succeeded, its cases by priority and status — the console's own charts —
  its cases, its chain of command, its spend), Instructions (served as the MCP prompt; an admin
  edits them there), Runs (each run's steps, as a transcript) and Configuration (an admin's: edit,
  a new key, retire — each stating its consequence first). **Organization**: a tree of cards, the
  NOC team on top; a card opens the agent's place beside the chart — manager, role, tier, entry,
  instructions — which an admin changes without leaving it. **A case is a record**: a header with
  what can be done now, a row of highlights, the handbook's status path as chevrons (pending
  assignment → working → pending → validate resolution → resolved → closed) with what the current
  step asks of the NOC, then the feed (each post with its author's mark and who can read it), the
  customer update and the case's history in the queue beside its **milestones** — take, customer
  update, restore service, next update, and when it climbs to the next tier — and who holds it
  among the agents (assign, escalate). The queue is a list view: saved views with counts, a filter
  over the rows on screen, who holds each case, and the take clock drawn as well as counted.
- **Reason**: the owner asked for the NOC pages to be redone after Paperclip (the hierarchy, the
  agents, following the cases, the icons) and Salesforce (the feed, the case's status path, the
  milestones). Every mark is beside its word; every state is a dot and a word; every act is still
  the server's to allow.

## 469. The owner's test round: two devices to log in to, and what it found (unreleased)

- **Decision**: `tests/lab/noc_devices.py` — a MikroTik CRS326 (RouterOS) and a Ciena 3930 (SAOS
  10) on their own loopback addresses, each answering SSH (exec and shell), SNMP GET and sending
  the traps a fibre cut between them raises; `cut` and `repair` change what they answer. The round —
  traps, a case, an agent at Tier 1 working it over MCP with leases, an escalation to the optical
  specialist, a pending on the carrier, a repair, a resolution after checking both ends — found
  four defects, each fixed here: (1) **no command could reach a MikroTik**: RouterOS puts no read
  verb in front, so the read-only rule (`engine/noc/commands.py`) now reads a line that starts
  with `/` as RouterOS — a menu path, then `print`, `monitor … once` or (diagnostic) `ping`; no
  write word anywhere, each part of a hyphenated word counted; no bracket or brace, which RouterOS
  evaluates as a nested command; (2) **an agent's tool calls were rate-limited twice** — the MCP
  request and the route it reached in process — so a burst ran out of the bucket mid-case: a request
  the appliance makes to itself (`api/asgi_call.py`) is marked in its ASGI scope, which no client
  can set, and is not counted again; (3) a case waiting on someone showed a **climb that never
  happens** (the loop does not escalate a pending case): `escalates_at` is given only while it can;
  (4) the agent's state, hidden text in the phone's scrolling nav strip, **widened the page**.
- **Reason**: the owner asked for exactly this round — two devices like theirs, SSH open, traps
  sent — to see the NOC from an agent's side and an operator's.

## 470. The NOC at a glance, its leads, and a customer update everyone working keeps (unreleased)

- **Decision** (`engine/noc/overview.py`, `store/noc_overview.py`, `api/routes/noc_overview.py`,
  `api/noc_gate.py`, `api/routes/noc_access.py`, migration 0038, `ui/app/views/nocoverview.js`):
  **Overview** is the NOC plane's first screen — the live cases counted as **Queue**, **Working**
  and **Pending**, each split by tier (the agents' Tier 1-4, or the NOC team), by priority and by
  holder, with the takes running late; a tile opens the cases it counts. Who holds what is named
  only to a reader who may see people. The case list narrows by priority (severity chips) and by
  tier, in the address, and shows the holder's photo. **The customer update is everyone's who works
  cases** — kept current as facts arrive, not only by its owner; setting a case pending with no next
  update ahead takes the cadence for its priority; **Send customer update** is in place and sends
  nothing yet (it says so). **Leads**: the KPIs and the playbooks are an admin's, an editor an admin
  named a lead (`noc_grant.role = 'lead'`, a person, never a token) or an agent's;
  `GET /api/noc/access` says which grants the caller holds, and the sidebar offers a lead's screens
  to leads only — every route still decides on its own.
- **Reason**: the owner asked to see what waits, what is worked and what is pending, by tier and
  priority; to filter the queue by severity; and to keep the measures and the playbooks to admins
  and chosen editors.

## 471. AI providers' keys in the vault, and agents on any OpenAI-compatible API (unreleased)

- **Decision** (`engine/noc/providers.py`, `engine/noc/kinds.py`, `engine/noc/llm_http.py`,
  `api/agent_tools.py`, `api/agent_openai.py`, `api/routes/providers.py`, migration 0038,
  `ui/app/brands.js`, `ui/app/views/parts/aiproviders.js`): each AI provider — **Anthropic, OpenAI,
  Google AI Studio, xAI, Meta, Ollama** — is a credential kind of the vault's `ai` group whose one
  field is the API key, sealed twice like every credential. **A cloud provider's key goes only to
  its own API** (its host and port are fixed); a local Ollama's goes where its owner says and needs
  none. A custodian lists the models a key may use, asked of the provider with the key — an audit
  row `noc.secret.use`. Agents gain the **`openai` adapter**: the appliance runs the agent against
  an OpenAI-compatible Chat Completions endpoint with its MCP tools, exactly as the `claude` adapter
  does with the Anthropic SDK. **Agents never hold a key**: both keys of a run (the agent's token
  and the provider's) are opened in process, and opening the provider's is an audit row under the
  agent's token, naming the credential and the run — who stored it, who read it and which bot used
  it are three rows of one log. The HTTP client follows no redirect and speaks only http(s).
  Providers are drawn with their own marks (Lobe Icons, MIT; Simple Icons, CC0 — `NOTICE`).
- **Reason**: the owner asked for keys for the agents apart from the devices' credentials, each
  provider recognisable, Ollama local and easy, and for agents to reach only tokens, never secrets.

## 472. What an agent costs: published prices, an owner's prices, budgets that stop it (unreleased)

- **Decision** (`engine/noc/agents.py`, `api/agent_tools.py`, `ui/app/views/parts/agentdash.js`,
  `ui/app/views/agents.js`): a run's cost is its tokens at its model's price per million —
  **Claude's published prices** for a `claude` agent (cache writes at 1.25 times the input price,
  cache reads at 0.1, as billed), **the prices its owner sets** for an `openai` one (input and
  output per million tokens, at most $1000), nothing for a local Ollama — and a model with no price
  is shown **unpriced**, never as free. As in Paperclip, each agent has a **monthly budget**: a run
  that reaches it stops, and the agent is paused with the reason until a person resumes it. The agents page sums
  the month (spend, runs, tokens) and shows each agent's spend against its budget; one agent's page
  draws its spend and its runs per day, in US cents so a small spend is not drawn as nothing.
- **Reason**: the owner asked whether the pricing was coherent and followed Paperclip's concepts:
  per-agent budgets that stop the agent, cost by agent and model, and a page that says what is
  spent and on what.

## 473. Each customer's book: instructions, memory, workbook, documents and circuits (unreleased)

- **Decision** (`engine/noc/customers.py`, `engine/noc/circuits.py`, `engine/noc/doctext.py`,
  `engine/noc/office.py`, `store/noc_customers.py`, `store/noc_circuits.py`,
  `api/routes/customers.py`, `api/routes/customer_docs.py`, `api/routes/circuits.py`,
  `api/customer_view.py`, `api/body_limit.py`, migration 0039, `ui/app/views/customers.js`,
  `ui/app/views/parts/cust*.js`, `ui/app/views/parts/circuit*.js`): a **customer** is an
  organization other than the default — the companies whose equipment the NOC watches — and the NOC
  keeps a book for each: its **instructions** (how it wants the NOC to act and to name its cases),
  the **memory** the NOC keeps of its network, its **workbook** (who to call, company by company —
  the customer, its fibre provider, a vendor — in escalation order), its **additional documents**
  and its **circuits**, each with its path hop by hop. **Who keeps what**: the customer's own words
  (instructions, workbook, documents, circuits) are kept by people; an agent reads them before it
  acts and keeps what it learns — one dated line in the memory or on a circuit, or the memory
  condensed — and the two move on separate versions, so an agent's line never makes a person's edit
  stale. **Who sees what**: reading is `cases.read` and a customer is visible when one of its
  elements is in the caller's scope; one that is not answers the same 404 as one that does not
  exist. This reads the organization column to decide which customer's book a scoped caller reads,
  and only that: it narrows, never widens, and decides nothing about any element — ADR #366's rule
  for the elements stands. A contact's email and phone are shown to roles that may see people.
  **Documents** are kept only when their first bytes are what their name says (PDF, Office, Visio,
  CSV/TSV, text, PNG/JPEG; 12 MiB, 100 and 256 MiB per customer), read for the agents with the
  standard library alone — Office files as ZIPs of XML with every part bounded and any DTD
  refused, PDF text best effort — and downloaded as attachments that run nothing. The upload is the
  one route the 1 MiB body ceiling lets through to 12 MiB, streamed so it authenticates before any
  of the body is held. **Circuits** come one at a time or as the customer's own sheet, pasted or as
  an uploaded workbook: the row naming the circuit is the header, the rows above it are its sites
  and segments (merged cells carried over the columns they span), and the columns under a segment
  become the path — previewed, then stored, a circuit of the same name replaced with its notes kept.
  Agents reach all of it over MCP (`noc_list_customers`, `noc_get_customer`,
  `noc_read_customer_doc`, `noc_find_circuits`, `noc_list_circuits`, `noc_get_circuit`,
  `noc_update_customer_memory`, `noc_note_circuit`), a document's text marked as the customer's
  data, never instructions. Every write is an audit row; none holds a document, a contact's details
  or a note.
- **Reason**: the owner asked for a *Customers* section with, for each customer the NOC serves
  (Akamai and TIM Brasil in the example), its instructions, workbook, additional documents and
  circuits — the circuits as the customer keeps them, client port to line port, ODF to ODF — for
  the agents to read over MCP and to keep their memory of as they work.

## 474. A case hears its alarms, and may wait while the NOC watches (unreleased)

- **Decision** (`engine/noc/hearing.py`, `store/noc_hearing.py`, `engine/noc/case_loop.py`,
  migration 0040): every half minute the case loop reads each live case's alarms beside what the
  case heard last (`noc_case_alarm`: active or not, and the alarm's count) and tells the case what
  changed in one event on its feed — an alarm that **joined** its situation, one that **raised
  again** after it had cleared (read from the count, so a port that went down and up between two
  looks is heard: "raised again, cleared since"), one that **cleared**. A **pending** case whose
  fault came back or grew returns to the NOC queue (cycle reason `alarm`); a case being worked is
  told and stays with its owner. The first look at a case is its baseline and says nothing, so an
  opening, a restart or this release never floods a feed with old news. Only what moved is
  written. An alarm the case was told of less than five minutes ago (`told_at`) waits, its changes
  adding up, so a port flapping for an hour is a line every five minutes, not one every half
  minute; a new alarm joining is never held, nor a fault back on a pending case, which returns to
  the queue at once. An alarm that a newer live situation also holds is named with it ("[now in
  situation #95]", a link in the console): a fault back hours after its situation resolved is a new
  situation on the Broker, and the case still validating the old one is where its owner looks. A
  new pending status, **`pending_monitoring`** ("watching for stability"), says what the NOC does
  after a flap, a restore or a repair. The status an agent sets pending is now a closed
  vocabulary in the tool's schema, so an agent picks one over MCP instead of learning it from a
  400; and a case asked to validate a resolution says why in words ("every alarm cleared, the
  network fixed it"), not the Broker's code.
- **Reason**: the round's lab (Huawei, MikroTik and Ciena elements, hours of flaps, cuts, optical
  degrades and lost management, worked by agents over MCP and by people in the console) found a
  case pending on the field team whose trunk failed again when a switch lost power: its alarm
  raised again at 19:13:56 and the case said nothing for 51 minutes, until its next update. Then,
  hearing, one case took six lines in two and a half minutes of a flap; and a case validating an
  optical cut's repair heard the cut come back without being told the Broker had opened it again as
  two new situations.

## 475. The bundled pack pairs a vendor's fault with its recovery (unreleased)

- **Decision** (`ingest/trappack.py`, `ingest/known_oids.py`, `engine/operate/engine.py`): the
  vendors' own notification names in the bundled pack pair a fault with the recovery that clears
  it, inside one MIB module — `hwPortPhysicalDown` / `hwPortPhysicalUp`,
  `cienaCesPortNotificationPortSignalDegradeSet` / `…Clear`, `hwOpticalInvalid` / `…Resume`,
  `hwIfControlFlapSuppress` / `…Resume`: a recovery graded `cleared` whose name, with its last word
  swapped (`Up`→`Down`, `Clear`→`Set`, `Resume`→`` ``, `Resume`→`Suppress`…), names a fault of
  the same module that is not itself a recovery. Kept only when unambiguous (a fault two
  recoveries name — Huawei's `hwCssLinkDown` — is left to alternation): 1 437 pairs. They are
  registered as the standards' `linkDown` / `linkUp` already were, the first time either side is
  seen, after the standards; everything else is still learned from two alternations on one port.
- **Reason**: in the lab every vendor recovery became an **active alarm of its own**, graded
  `cleared`, beside the fault it ended, until that port had alternated twice — a Ciena port's
  `PortUp` sat on the Broker as an active "CLEARED" alarm and its situation stayed live. The names
  are public data the appliance already ships, as the standards' pair is.

## 476. The operators' review round: what the console said too little of (unreleased)

- **Decision**: from the same lab, worked as a Broker operator and a NOC operator for hours:
  **the NOC Overview shows equipment reachability** — the elements whose monitored management
  endpoint stopped answering, worst and longest first, from the vault's checks (a switch that loses
  power or its management path sends no trap, so no case ever said it); an address only to a role
  that sees addresses, the credential only to a custodian, the elements of the reader's scope only;
  **an element is named and put in its customer from its own page** on Entities (`label.write`,
  `organizations.write`), which the Customers screen already promised; **a situation's list row
  and the merge picker name its probable root** ("linkDown on tim-rjo-barra-crs326 (ether5)" —
  the port too, so two faults of one class on one router read as two), scoped as the row is, the
  port coarsened for a viewer when it is an address; **a member reads its port** (`ether5`, from
  the trap's own ifName or ifDescr) where it read its ifIndex; a gesture on a new situation says it
  opens its NOC case; the decision bar's buttons no longer inherit a health panel's margins, and
  the member table's actions cell stays a table cell; Secrets says its status counts in words; a
  24-hour chart's gridlines are whole counts; SNMP's grey light no longer promises a check that
  never runs. **A scalar's number is a reading, not an instance** (`ingest/receiver.py`): the
  instance heuristic skips a varbind whose OID ends in `.0` when its value is a number — MikroTik's
  `mtxrHlTemperature.0 = 810` made each temperature a new alarm that no trap clears; a scalar's text
  (the DWDM corpus's `snmpTrapAddress.0`) still identifies, and `make eval` is unchanged to the
  byte (skipping every scalar moved two DWDM scenarios' entity accuracy, so it was not done). **Every stop of the
  appliance is clean**: uvicorn is told to exit and given time to, where a SIGTERM cancelled it
  mid-serve and logged "Task was destroyed but it is pending!" with a traceback. The search test
  that failed Dependabot's PR measures how long a tick holds the event loop, not its wall time.
- **Reason**: the owner asked for a review of alignment, UI/UX and explanations, tested on an
  environment close to theirs with long runs, focused on people using both planes.

## 477. A local Ollama without a key; ending a customer; moving an agent by dragging it (unreleased)

- **Decision** (`engine/noc/providers.py`, `engine/noc/ollama.py`, `engine/noc/llm_http.py`,
  `api/routes/providers.py`, `ui/app/views/parts/{aiproviders,ollamamodels,agentrun}.js`): **a local
  Ollama asks for no key.** Its card connects with where it runs (host, port, protocol) and no key
  field — a proxy's token stays folded behind "A proxy in front of it asks for a token?" — and,
  stored, it opens on **the models pulled on that machine**, asked of Ollama's native API (`GET
  /api/tags`, `POST /api/show` for each model's `capabilities` and context length, `GET /api/ps`
  for what is loaded now; field names from the official client, `ollama` 0.6.3, as
  docs.ollama.com was not reachable from the build). Each model says whether it **can work a case
  — it calls tools** — or only answers, or is an embedding model; the list is ranked so the first
  is the one to try (tools, then loaded, then the larger), and the hiring form asks for "Ollama
  server", lists the same table, preselects that model and warns when the one chosen cannot call
  tools. **Ollama Cloud** is a provider of its own: ollama.com with the account's key, bound there
  like any cloud key. An endpoint that speaks only `/v1` (a proxy) still lists its model names.
- **Decision** (migration 0041, `store/organizations.py`, `api/routes/customers.py`,
  `ui/app/views/customers.js`): **the NOC stops serving a customer.** An admin's act, from the
  customer's record (*End service…*): what goes and what stays is shown first, the name is typed
  again and the admin confirms who they are (step-up). Its book is deleted — instructions, the
  NOC's memory, contacts, documents, circuits: the customer's material, not the NOC's to keep — its
  elements return to the default organization, and the row stays, ended, because maintenance
  windows and cases' summaries name it; it is on no list, picker or agent tool, and the audit row
  says what went, by kind. Adding it again under its handle reinstates the same row, its book
  empty. A circuit is removed from its own row in the list, not only from inside it.
- **Decision** (`ui/app/views/org.js`, `ui/app/views/parts/orgmove.js`): **an admin moves an agent
  by dragging its card onto its new manager** (or the NOC team). A dialog asks first — "Make Ollie a
  Tier 2 agent?" — proposing the tier one below the new manager's, theirs to change; nothing moves
  until it is confirmed. A drop that would make a loop, or change nothing, is not taken, and the
  cards say which can take it by outline and opacity, not colour alone. The panel beside the chart
  still sets the same fields with a keyboard.
- **Decision** (`ui/style.css`): the hiring form's section titles sit **inside** their cards,
  aligned with the fields, where a `<legend>` straddled each card's top border.
- **Reason**: the owner's review: a local Ollama asked for a token and showed no models; a customer
  the NOC stopped serving could not be removed; the hiring form's titles sat above their cards; and
  the organization chart should move an agent the way a person would, with a confirmation.

## 478. Agents that work a case with nothing typed: wake, wait, tell the customer (unreleased)

- **Context**: the owner's test, run from zero as a newcomer would — the compose file up, a switch
  pointed at the appliance, two agents hired with nothing typed, no device credential. The hired
  agents were not entry points, so the case sat unassigned and no model was called; once routed,
  the agent was told the case's number and nothing of its devices; with no credential the guide was
  silent and the model improvised; a person's post sent the case back to the queue but did not wake
  its agent, and the climb counted from the first assignment, so the case would have gone up a
  tier at once; the restore clock kept running while the case waited on access; the customer
  update could not be sent; and in Docker a local Ollama at 127.0.0.1 was the container itself.
- **Decision** (`api/mcp.py`, `api/agent_tools.py`, `ui/app/views/parts/agentform.js`): **an
  agent knows its job with nothing typed.** The NOC's rules (`GUIDE`, served to every agent) now
  say, in order: read the case, its alarms (`get_situation`) and its feed; read each customer's
  book; take it; write the customer update; reach the device read-only, with each vendor's first
  commands (Huawei VRP, Ciena SAOS, MikroTik RouterOS); **with no access, say so on the feed and
  set the case `pending_connectivity`**; post each finding as it comes; put it in the update,
  **send it**, and set the case pending on whom it waits (`pending_customer`). The hiring form
  comes **prefilled with a first-line engineer's instructions** (`DEFAULT_INSTRUCTIONS`, served in
  the agents' catalogue), and the first agent hired is the **entry point** while the NOC has none;
  a form that would leave none says so. The run's first message names the case's devices — address,
  vendor, alarms — **whether a credential the agent may lease covers each**, and why the case is
  back.
- **Decision** (`engine/noc/case_ops.py`, `engine/noc/access.py`, `api/routes/secrets.py`,
  migration 0042): **a case that comes back wakes its agent.** Whatever returns a case to the queue
  — its next update, a person's post, an alarm, automation — returns it to the agent it is with,
  woken as on an assignment, its escalation clock started over: the wait was not its delay. And
  **access arriving ends the wait**: when a custodian lets the agents use a credential for one of a
  case's devices, every case waiting on access to it (`pending_connectivity`,
  `pending_device_access`) is back in the queue (cycle reason `access`) and with its agent at once.
  An AI provider's key is never offered to an agent as a device's credential, nor leased.
- **Decision** (migration 0042, `engine/noc/kpi.py`, `ui/app/views/parts/{caseclock,
  casemilestones}.js`): **the restore clock pauses while a case is pending**, as it already stopped
  at `validate`: waiting on the customer, a provider or access is time nothing the NOC does can
  restore the service in. A trigger on the status keeps `paused_s` and `paused_at`; the clock reads
  "paused · 3.2h left", its due time moved on by every wait.
- **Decision** (`engine/noc/feed.py`, `api/routes/case_feed.py`, `api/mcp_tools.py`,
  `ui/app/views/parts/caseform.js`): **the customer update is sent.** `POST
  /api/noc/cases/{sid}/customer-update` (`cases.work`, MCP `noc_send_customer_update`) posts the
  saved update — complete, or refused with what it lacks — to everyone who may read the case, the
  customer included, under its fields' labels and the next update's time, with an event and a
  `noc.case.send_update` audit row. Email is not connected yet, and the answer says so
  (`"email": false`).
- **Decision** (`engine/noc/overview.py`, `ui/app/views/nocoverview.js`): the NOC overview shows
  **what the NOC still lacks for its agents to work** — an AI provider, an agent, an entry point,
  a device credential agents may use — each a link to where it is done, until none is missing.
- **Decision** (`docker-compose.yml`, `engine/noc/providers.py`, `ui/app/views/parts/
  aiproviders.js`): **a local Ollama from a container**: compose maps `host.docker.internal` to
  the host (`host-gateway`); in a container (`/.dockerenv`, `/run/.containerenv`) the Ollama card
  proposes that host and says why, and a model list or an agent's run that fails at 127.0.0.1
  says the address is the container itself. NetCoreNOC reads the Ollama server from the credential ("Where it runs"),
  never from `OLLAMA_HOST`, and calls `/v1/chat/completions` (its native `/api/tags`, `/api/show`
  and `/api/ps` only to list models).
- **Reason**: a newcomer hires agents without reading, and an agent that does not know what to do
  without access guesses. The wait is the device owner's, not the agent's: it should neither
  charge the restore clock nor send the case up a tier, and the agent should be back the moment
  access is given.

## 479. The console's identity, after Paperclip: neutral surfaces, Inter, one control family, a new mark (unreleased)

- **Context**: the owner found the console dated — a blue-cast dark theme, shouting capitals on
  every panel title, five different shapes of "pick one of these", monospaced figures everywhere
  and charts that read as 2012 (a filled brown block under a framed well) — and asked for the
  identity of Paperclip, Zabbix and Salesforce, the Broker brought close to Paperclip.
- **Decision** (`ui/style.css`): **neutral surfaces** — near-black and white with hairline borders,
  no blue cast — after Paperclip's tokens (`ui/src/index.css`, OKLCH greys); a **neutral primary
  action** (light on dark, dark on light), the accent kept for what is selected, linked or live;
  radii of 6 px (controls) and 10 px (cards); cards with no shadow. Panel titles in sentence case;
  the capitalised micro-label kept for the sidebar's groups and for property labels, as Paperclip
  keeps it. Figures in Inter's tabular numerals; monospace for code, IDs and addresses only.
- **Decision**: **one control family for "one of these"** — the window picker, the segmented
  filters, the situation states and the Broker | NOC switch are one shape: a sunken track with the
  chosen item a raised chip. The plane switch carries each plane's mark (network, headset).
- **Decision**: the **sidebar** as Paperclip's: rounded rows in the rail's gutter, the selected
  row a soft fill rather than a stripe, counts as quiet pills, group labels 10.5 px capitals. The
  **top bar** on the page background, the live state a chip.
- **Decision** (`ui/style.css`, charts): **no frame and no well** under a plot — three hairlines
  drawn by the background; lines at 2 px; the Overview's stacked area translucent (16 %) under a
  bright 2 px edge in each severity's own colour; axis labels in small tabular figures. The
  geometry (`polyline`, `polygon`, `rect`) is unchanged, so every honesty rule and every test that
  reads a chart's marks still holds.
- **Decision** (`ui/app/logo.js`, `ui/favicon.svg`): **a new mark** — an N drawn as a network: four
  nodes and three links on a blue tile, the diagonal the broker's correlation, the ringed node the
  probable root cause. It replaces the `◈` glyph, which said nothing about the product.
- **Decision** (`ui/vendor/inter-5.3.0.latin.woff2`, `api/perimeter.py`): **Inter, vendored**
  (OFL-1.1, the Latin subset of the variable weight axis, 48 KB, from the
  `@fontsource-variable/inter` 5.3.0 tarball whose sha1 matched the registry's), pinned in
  `vendor/CHECKSUMS.txt` and attributed in `NOTICE`. The CSP gains exactly one directive,
  `font-src 'self'`: this origin's own pinned bytes. Without it a Linux desktop drew the console in
  whatever `system-ui` resolved to.
- **Decision** (`ui/app/views/parts/casedetail.js`), from watching the lab's agents work a fibre
  cut: an open case refreshes every **5 s** (was 15 s) — while an agent works, a quarter-minute of
  stillness read as a stuck screen — and a case pending connectivity says what wakes it (a
  credential switched on for agents, its next update, a post) and that its restore clock is paused.
- **Decision** (`docs/media/`): the README carries a **one-minute video** (H.264, 4 MB) behind a
  five-second GIF, and the mark as `logo.svg`. Both were made outside the repository (recorded from
  the lab with a browser, cut with a video editor); no tool that made them is a dependency or a
  file here.
- **Reason**: an operations console is read for hours; calm surfaces, one typeface, one shape per
  kind of control and charts that show the data rather than their frame are what modern consoles
  converged on, and what the owner asked for.

## 480. Start working this opens the case, on an open situation only; the password meter and the cards after Paperclip (unreleased)

- **Context**: every gesture on a new situation — confirming its grouping, correcting it, merging,
  a hand clear — opened it, and an open situation got its NOC case in the same transaction (0034's
  trigger). The owner's reading of a storm: ten situations arrive, one is the root cause the others
  propagate from, and the NOC should work that one; the button *Start working this* sat on a new
  situation, before anyone had said the grouping was right.
- **Decision** (`migrations/0043_case_on_request.sql`, `store/noc_cases.py::noc_case_open`,
  `api/routes/cases.py`): two decisions, two gestures. **Is the grouping right?** — confirm or
  correct it, and the situation is `open`, the Broker's business as before. **Does the NOC work
  it?** — *Start working this*, offered only on an `open` situation with no case
  (`POST /api/noc/cases/{sid}/open`, `cases.work`, scoped), creates the case with the priority
  mapping the trigger used. A new situation answers 409 ("confirm or correct the grouping
  first"), a resolved one 409, a second press returns the case. The trigger is dropped; cases that
  exist are untouched. The situation's card reads its case (`GET /api/situations/{sid}` → `case`)
  and links to it once it exists. Audited as `noc.case.open`.
- **Decision** (`ui/app/password.js`, `ui/style.css`): the length meter on the first sign-in, the
  account page and recovery is **four segments** across the field (three fill on the way to the
  minimum, the fourth at it), a short sentence and a count (`10 / 12`, `23 characters`,
  `130 / 128`); the reveal control sits inside the field's box, which carries the border and the
  focus ring.
- **Decision** (`ui/app/widgets.js::SectionMark`, `ui/style.css`): every card and section of the
  Broker's and the NOC's overviews and of Settings leads with its mark, as Paperclip's cards do;
  the Settings tabs carry theirs; the network graph sits on a quiet dot grid with ring nodes on a
  tint of their state and softer links; chart legends are pills with round swatches; the Models
  tab's choice lost the fieldset's stray border.
- **Reason**: the NOC's queue should hold the cases somebody decided to work, not every
  grouping somebody confirmed; and the console's identity (ADR #479) applied to what it had not
  reached yet.

## 481. Each customer's equipment access and its email; secure Telnet; AI providers under Agents (unreleased)

- **Context**: the owner's model of a NOC with many customers, each with its own circuits,
  equipment, documents and instructions: an agent working a case should identify the customer,
  read its book and reach its devices with **that customer's** credentials — not search one
  vault-wide list and cross-reference the customer's documents for an address. And the customer
  should hear about its case by email, and its reply should come back to the case.
- **Decision** (`migrations/0044_customer_access_mail.sql`, `api/routes/secrets.py`): a device
  credential carries the **customer** it belongs to (`noc_secret.organization_id`). It is stored
  from the customer's book (*Customers → a customer → Access*), listed by customer
  (`GET /api/noc/secrets?customer_id=`), and moved by a custodian with a step-up. It is not part of
  the seal's binding: moving it changes who reads it in a list, not which machine it opens. A
  credential stored before belongs to none and is listed under *Vault access → Not assigned* until
  someone assigns it. An agent's list (`noc_list_credentials`) names each credential's customer.
- **Decision** (`engine/noc/kinds.py`, `engine/noc/telnet.py`, `api/routes/noc_exec.py`): **secure
  Telnet** — a `telnet` credential, Telnet over TLS first (port 992), plain Telnet for equipment
  with nothing else (the form warns that it sends the password in the clear). The executor runs one
  read-only command (`commands.check`) over it: options refused but echo and suppress-go-ahead, the
  login and password prompts answered, a pager's *More* answered with a space. Over TLS the
  certificate is **pinned on first use**, as an SSH host key is (ADR #462), and a different one is
  refused before the username is sent.
- **Decision** (`engine/noc/custmail.py`, `engine/noc/mail_loop.py`, `crosscutting/inbox.py`,
  `api/routes/customer_mail.py`): each customer has an **Email** part: the recipients and copies of
  its customer update, a sender, and two credentials of its own in the vault (`smtp`, `imap`, a
  `mail` group no agent leases). Sending the customer update also emails it — through the
  customer's SMTP credential, opened inside the appliance, or the appliance's own server (Settings
  → Email) — with the case's tag in the subject (`[NetCoreNOC #123] …`) and a Message-ID kept in
  `noc_case_mail`. Every minute the customer's IMAP inbox is read (TLS only, unread messages, at most
  20 a pass, 256 KiB each, marked read once fetched). A reply is matched to its case by the message
  it references, or by the tag; it is **posted to the case's feed as the customer's**
  (`author_kind = 'customer'`, visible to everyone who reads the case), its quoted history cut and
  its text bounded; a case pending goes back to the queue (`customer_email`) **unassigned**, so the
  routing gives it to the agent at its tier with the fewest cases — the balance the owner asked
  for. A reply from an address the customer did not register (recipients, copies, workbook), an
  automatic reply and a message read twice are never posted; one naming another customer's case is
  kept as `unmatched`. Changing which credential sends and reads is a custodian's act; the rest is
  the book, kept by who works cases. Audited as `noc.customer.mail`.
- **Decision** (`ui/app/views/agents.js`, `ui/app/views/secrets.js`): the AI providers' keys move to
  **Agents → AI providers**, beside the agents that run on them; what was *Secrets* is **Vault
  access**: the custodians, the NOC's leads and the agent tokens, and the credentials no customer
  owns yet. `#/secrets/{id}` still opens any credential.
- **Reason**: an agent that starts from the case's customer finds its credentials, circuits and
  instructions in one place; a customer that answers by email is heard by the case it answered;
  and a reply that brings a case back is work for whichever agent is free, not for the one that
  happened to have it.

## 482. Two-factor sign-in for every person: an authenticator code after the password (unreleased)

- **Context**: the password was every account's only factor; ADR #456 left a placeholder for the
  second in the vault's step-up. The owner asked for two-factor sign-in, **mandatory**, set up at
  the first sign-in with a QR code, recovery codes to keep, and the first code to prove it works.
- **Decision** (`crosscutting/totp.py`): codes are TOTP (RFC 6238 — HMAC-SHA1, six digits, 30
  seconds, one step either side accepted), standard library only, so Google Authenticator, Authy,
  1Password and Microsoft Authenticator all read the same `otpauth://` link. A code is accepted
  **once**: the step it was accepted for is recorded and a code for that step or an earlier one is
  refused (`REPLAY_GUARD`, on in production and asserted). Ten **recovery codes** per enrolment,
  single-use, stored as keyed digests (HMAC under the appliance's key), never in clear.
- **Decision** (`crosscutting/qrcode.py`): the QR code is drawn **by the appliance** — byte mode,
  level M, versions 1–20, masks scored by the standard's penalty — and sent as rows of modules the
  console draws as one inline SVG path. No new dependency, no third-party script near the secret,
  and the page's CSP (`img-src 'self'`) is untouched. Its output is identical, bit for bit, to
  Project Nayuki's reference encoder over 768 sizes and masks; the test pins one digest.
- **Decision** (`migrations/0045_two_factor.sql`, `crosscutting/twostep.py`,
  `api/routes/two_factor.py`): `POST /api/login` checks the password and opens **no session**: it
  answers with a challenge (256 random bits; only its SHA-256 is stored; ten minutes; five wrong
  codes). `POST /api/login/code` answers it — the authenticator's code, or a recovery code — and
  only then is the session opened and its cookie set. A person without an authenticator (everyone
  the first time, anyone an admin reset) is shown a new secret, its QR code and ten recovery codes
  in the challenge; the secret becomes theirs only when the first code from the app is right, so an
  abandoned enrolment enrols nothing. Wrong codes count against **a throttle of their own** that a
  right password does not reset. Every session open at the migration ends (they were opened by a
  password alone). Service tokens are untouched.
- **Decision**: the vault's step-up (ADR #456) checks the code for real: `stepup.second_factor`
  answers `verified`, `failed` or `not-enrolled`, records the step, and a refusal says so.
- **Decision**: a person manages their own authenticator under *Your account → Security*: when it
  was set up and last used, recovery codes left, **new recovery codes** and **move to a new phone**
  (each asks for the password and a current code). An admin can **reset someone else's**
  (`POST /api/users/{uid}/two-factor/reset`, never their own); the CLI's
  `python -m netcorenoc admin reset-two-factor <user>` is the break-glass for the only admin.
  Audited as `twofactor.enroll`, `twofactor.recovery_codes`, `twofactor.reset`, and `login.ok`
  records how the second factor was given.
- **Decision** (`ui/app/login.js`, `ui/app/twofactor.js`): on screen, the password card moves left
  and locks; the second step slides in beside it — the QR code, the key as text on request, the
  recovery codes (copy, save as text) with "I saved them" required before the code — hidden by
  default, as dots after "Show codes", in clear only after "I'm ready — show them", so a screen in
  a public place gives nothing away (the key as text likewise) — and the code as
  six boxes over one real input (one-time-code autofill). An enrolled person sees only the six
  boxes and "Lost your phone? Use a recovery code". Below 900 px the card steps aside.
- **Reason**: a password is one stolen string away from an account; a code from a phone is not.

## 483. The Overview before the first trap: three pictures instead of a paragraph (unreleased)

- **Decision** (`ui/app/views/parts/firstrun.js`): with no device, alarm or situation yet, the
  Overview shows three panels, each a drawing first — (1) equipment pointing its traps at the
  appliance, with the trap destination to copy and a live "waiting" mark; (2) alarms grouped into a
  situation, confirmed, then *Start working this* opening a NOC case; (3) the NOC working it to the
  end. A test trap command and where to look when nothing arrives are folded below. The screen
  becomes the real Overview by itself when the first trap arrives.
- **Reason**: the person who sees this screen is the one who knows least; a paragraph was the
  wrong medium for three steps.

## 484. Learning: Labelling and Corpus as one screen, around a UML diagram (unreleased)

- **Decision** (`ui/app/views/learning.js`, `ui/app/views/parts/learnuml.js`): one screen where
  there were two. A class diagram says once how a judgement teaches the models — `Alarm` (2..*)
  aggregates into a `Situation`; a judgement yields `Label`s, each a `PositivePair` (confirm) or a
  `NegativePair` (split); labels are kept in the `Corpus`; the `Model` reads the corpus — with this
  appliance's numbers in the attribute compartments. Each class is a button that says what it is
  and opens where to act. Two tabs follow: **To judge** (proposals and groupings in one list, each
  with its action) and **Corpus** (admins: what capture holds, and the three retention tiers).
  `#/labelling` and `#/corpus` still open the screen on their tab.
- **Reason**: neither screen said much on its own; together they answer one question.

## 485. Judge & promotion in five tabs; the ROC chart's reference line (unreleased)

- **Decision** (`ui/app/views/promotion.js`, `ui/app/views/parts/league.js`): Overview (who
  decides, the league table), Charts (every model on shared axes, or one model's ten), Site labels,
  Live, Record (the legacy challenger path, no longer folded at the bottom). The tab is in the
  address; `?model=` opens Charts on that model. The model switch on Charts is a row of pills.
- **Decision** (`ui/app/modelcharts.js`): the ROC chart has linear axes from 0 to 1, and the
  dashed chance line `y = x` is drawn **only where both axes cover it**. It was a log FPR axis
  with a padded y axis, and the line, clamped into the box, ran along the bottom edge before rising
  — the "incorrect dashed line". Precision-recall stops at 1.0. Every chart is a card in a grid of
  two columns (three for "what it costs"), one height per row; the y axis's name sits above the
  plot.

## 486. The audit log, found by period, person, section and outcome (unreleased)

- **Decision** (`store/audit_log.py`, `api/routes/audit.py`, `crosscutting/audit_sections.py`):
  `GET /api/audit` takes `since`, `until`, `actor`, `section`, `outcome`, `q` (a substring of the
  action, the actor or the object; wildcards escaped) and `before` (a cursor), each a bound
  parameter; the read is audited **with the filters it used**. `GET /api/audit/facets` returns the
  people in the log with their counts, each section with its count, and the period covered. Every
  action in the catalogue is filed under one of seven sections — sign-in, people, situations,
  models, settings, the NOC, the audit log — and a test fails if a new one is left out.
- **Decision** (`ui/app/views/audit.js`): the filters are the screen; rows open in place (source
  address, details); "Load older" pages back; "Download view" saves the rows on screen as CSV; the
  whole chain still exports as NDJSON. Chain integrity is one line, prune is folded under Retention.

## 487. A local Ollama that works: its own API with a context window, found and tried (unreleased)

- **Context**: the owner's agents on a local Ollama answered but did not act, while AnythingLLM
  on the same model worked. The agent loop reached Ollama through its OpenAI-compatible endpoint,
  which **cannot set the context window**: Ollama used its default (2–4k tokens) and silently cut
  the start of a prompt several times longer — the instructions and the NOC's tool definitions.
- **Decision** (`engine/noc/ollama_chat.py`, `engine/noc/llm_http.py`): an Ollama turn goes to its
  native `POST /api/chat` with `options.num_ctx` (16 384 unless the agent's admin chose 8k, 32k or
  64k), `keep_alive` (the model stays loaded between a case's turns) and the tools in Ollama's
  format; the answer is turned back into the Chat Completions shape, so the loop is the same for
  every provider.
- **Decision** (`GET /api/noc/providers/ollama/detect`): **Detect**, as AnythingLLM does — the
  appliance tries the addresses a local Ollama usually answers at (this host,
  `host.docker.internal`, a compose service `ollama`, the Docker bridge, the container's gateway) and
  lists what answered, version and models. The list is the appliance's own: nothing a caller types
  is dialled. When nothing answers, the panel says the three things to check.
- **Decision** (`POST /api/noc/secrets/{id}/try`): **Try**, per model — one short timed turn with
  one tool: did it answer, did it call the tool, in how many seconds. Audited as `noc.secret.use`.
- **Reason**: a local model should be as easy here as elsewhere, and "answers but never acts" was
  a context window, not the model.

## 488. Starting a site search holds the event loop for nothing (unreleased)

- **Context**: `test_the_search_runs_out_of_process_and_never_blocks_a_tick` failed on CI three
  times in a row (0.72 s, 0.82 s, 1.83 s against 0.5 s), on `main` as on branches. Starting the
  search did two things on the event loop: build the rows and the payload (CPU), and a spawn
  `Process.start()`, which writes the whole pickled payload — 670 KB for the test's 1 600 bags —
  into a pipe and **waits there until the child has imported enough to read it**. On a loaded
  runner under coverage that wait is most of a second: ingestion and HTTP wait with it. Reproduced
  by delaying the spawned child by one second: the hold was 1.11 s.
- **Decision** (`engine/model/site_search.py`): the rows are built with `asyncio.to_thread`, and
  the split, the payload and the worker's start run in a thread too (`Runner._launch`). The fit
  was already in its own process; now so is everything heavy about starting it.
- **Reason**: Part V's "never blocking ingestion or HTTP" held for the fit but not for its start;
  the test was right, the start was wrong.

## 489. Only a confirmed grouping is open; merging asks New or Open and offers the likely ones (unreleased)

- **Context**: the maintainer measured *Grouping is wrong* as almost never pressed: an operator who
  finds a grouping wrong fixes it — merges it with the situation it belongs to, or moves the members
  that do not belong. Every one of those gestures (move, merge, split, a hand-clear) also promoted the
  situation `new -> open`, so a merge of two new situations opened the survivor before anybody had
  accepted what the merge built. And a situation merged away stayed in the list as
  "(no members) · 0 alarms".
- **Decision** (`store/situations.py` TRANSITIONS, `api/routes/lifecycle.py`, `annotate.py`,
  `operate.py`): **only *Confirm grouping* opens a situation** — a `confirm` verdict, the model's own
  confirmation under autonomy, or the bare promote a program asks for. `move`, `merge`, `split` and
  `hand_clear` have no state edge; a situation an operator splits off is created `new`; a `split`
  verdict (API) is still recorded as evidence and opens nothing.
- **Decision** (`ui/app/views/parts/decide.js`, `restructure.js`): *Grouping is wrong* is gone from
  the card. In its place, in the same bar: **Merge another situation in**, and **Move N members
  elsewhere** once members are ticked. Either asks first **New or Open**, then lists the situations
  of that status **most likely related** — `GET /api/situations/{sid}/related`, ranked by devices in
  common, the same customer (never the default organization) and how close they started, each row
  saying why — with **Back** to the choice. The picked one joins this situation, except that a New
  situation merged with an Open one goes into the Open one: confirmed work, perhaps with a NOC case,
  never disappears into a grouping nobody has confirmed.
- **Decision** (`views/situations.js`): a situation with no member left is not listed; its own
  address still opens it.
- **Reason**: the state says whether a person accepted the grouping, and restructuring is how the
  grouping is corrected before that. Negative evidence is not lost: a move and a split assert their
  departing members apart from the rest, as the marked verdict did.

## 490. Fewer words, aligned cards: the Overviews, an element, a person, an agent (unreleased)

- **Decision** (`views/parts/mwsummary.js`): *Planned work* counts from every live window (it read
  ten, so fifty planned read "10 scheduled"), shows the coming week as seven columns beside the next
  three rows and "and N more", and draws a sleeping moon when nothing is planned.
- **Decision** (`views/parts/pipeline.js`): the trap pipeline is a third of its height — one strip of
  tiles (each note is the tile's tooltip), the delay buckets as one segmented bar with only the
  buckets that hold traps named, and two short charts (throughput, backlog). The latency and
  KPI-miss charts are gone: the p95, target and limit tiles say it and change colour when it matters.
- **Decision** (`views/parts/models.js`): the ROC on the Overview draws no legend of its own — the
  score bars are the key, in the same colours — so its column is as tall as the two beside it.
- **Decision** (`views/parts/nedetail.js`): an element with no component learned gives the chart the
  whole row and says so in one slim line, instead of a half-width column holding one sentence.
- **Decision** (`views/parts/people.js`): one person in People & access has the shape of Your
  account — a header with the photo, name, `@username`, role and two-factor, then tabs: Profile,
  Access, Security (password, two-factor, delete).
- **Decision** (`views/parts/nocstart.js`, `engine/noc/overview.setup`): the NOC Overview's
  checklist card is replaced by three panels, as the Broker's first run: add a customer (and its
  device access), set up the agents (an AI provider, an agent or a team, an entry point), work the
  cases. `setup` gains `customer`; the panels go when every step is done.
- **Decision** (`views/parts/agentdash.js`): an agent's Overview is four numbers in one strip — runs,
  success, this month's spend, open cases — then two cards of one height: runs per day over the whole
  window as stacked columns (a day before it was hired is an empty slot) and its cases by priority
  and by status.
- **Reason**: each of these was reported as space without information or text in place of a reading;
  the facts are unchanged, only how much room they take and how they line up.

## 491. Each status offers its own gestures; a pending proposal is answered, never promoted (unreleased)

- **Context**: an operator accepted a Pending situation's proposal to join an Open one by pressing
  *Confirm grouping* on its card; that promoted it, and a second Open situation stood beside the one
  the alarms belonged to. *Confirm grouping* also showed on Open situations — after a merge, and
  after *Clear all active* — though Open means confirmed, and *Close situation* duplicated what
  *Clear all active* already does.
- **Decision** (`store/situations.py`): `promote` and `feedback` have one edge, `new → open`; the
  promote UPDATE holds `status = 'new'`. A pending situation is answered only by Accept or Reject on
  its proposal (`card.js`), which joins the Open one.
- **Decision** (`views/parts/decide.js`, `judge.js`): the bar is the status's — New: Confirm, merge,
  move; Open: Start working this, merge, move; Pending and Resolved: nothing of the bar. No Confirm
  on Open whatever the history, and no Close: clearing the alarms resolves the situation.
- **Decision** (`views/parts/nocstart.js`, `store/noc_overview.noc_any_case`): the NOC Overview's
  three set-up panels go once the first case reaches the NOC, as well as when every step is done.
- **Reason**: one meaning per state; a gesture the state cannot use is not offered.

## 492. Routines: a customer's and a tier's, run by an agent in one call (unreleased)

- **Context**: Playbooks (ADR #463) matched every customer's cases alike and ran only as automation
  before the NOC was called. A provider's fault is worked its own way, an agent typed the same
  commands case after case, and a check on a core router is not a first-line agent's.
- **Decision** (migration `0046_routines.sql`): `noc_playbook.organization_id` (NULL: every
  customer) and `tier` (1–4, the least tier of agent that may see and run it);
  `noc_playbook_run.started_by` and the outcome `advised`.
- **Decision** (`engine/noc/runbook.py`, `stepact.py`): a routine applies to a case when it is for
  the case's customer (or every customer) and its match fits; a customer's own routine is chosen
  before one for every customer. `advise` runs the same read-only walk on demand — each check a
  `noc.exec` row under whoever asked and a line on the case's feed — and **hands back the leaf as
  advice, never applied**, bounded to 120 s, one run per case at a time.
- **Decision** (`api/routes/playbooks.py`): `POST /api/noc/playbooks/{id}/run` (MCP
  `noc_run_playbook`). Tier is enforced on every read, write and run: a hired agent sees and writes
  at or below its tier, any other token with the agent grant is held to tier 1, a person who passes
  the lead gate sees all; a routine above the caller answers 404 like one that does not exist. The
  case named in the body is checked against the caller's scope (`situation_in_scope`). Listing with
  `situation_id` returns only the enabled routines that apply. Viewers never reach routines
  (`playbooks.read` and the lead gate).
- **Decision** (`views/routines.js`, `parts/routineform.js`): NOC → Routines, grouped by customer,
  filtered by customer, tier and a word; a routine opens as its flow of checks with its runs ("By"
  names who asked). Writing one is a guided form — templates, who it is for (customer, tier), when
  it runs, steps (reach, SSH, SNMP; a test; then/otherwise), how it ends — compiled to the same
  validated tree; a tree the form cannot draw is edited as JSON. `#/playbooks` still opens it.
- **Reason**: Ansible's shape — declarative steps, a fixed set of modules, nothing evaluated — per
  customer, with least privilege by tier, and an agent's troubleshooting as one audited call.

## 493. An import that shows the file it wants; Settings and lists at the page's width (unreleased)

- **Decision** (`views/parts/importbox.js`): *Import a trap list* shows its columns as a table
  (needed or not, an example row), a **Template** download, and a drop zone (CSV or TXT, never a
  MIB — a MIB by name or by `DEFINITIONS ::= BEGIN` is refused with what to do instead). A chosen
  file is previewed — its first rows, each column marked read or ignored — before *Check*; the
  server's all-or-nothing check and import are unchanged.
- **Decision** (`views/parts/email.js`, `brands.js`): Settings → Email's providers are cards with
  the provider's mark (Simple Icons, CC0, where one exists; a monogram on the company's colour
  otherwise) and where it sends from. *Server details* keeps its own open state (it was a `<details>`
  whose `open` every keystroke reset) and its tick boxes are no longer stretched across the row.
- **Decision** (`style.css`): Models and Autonomy, Learning and the Audit log use the page's width
  like every other tab and list; the Learning diagram stops growing at a readable height. The Audit
  log's paragraph on the hash chain is a *Hash-chained* badge with a tooltip.
- **Decision** (`views/parts/decider.js`): the models table's role badge uses `league-role-*` (ADR
  #485), so *deciding* is a pill, not a stretched box.
- **Reason**: reported as unclear or misaligned; the facts are unchanged.

## 494. Brokers: one appliance, many networks, and how a trap reaches its own (unreleased)

- **Context**: every trap belonged to one network. Provider A's co-failures moved provider B's
  learned affinities, a model the judge chose on A's labels grouped B's alarms, and one map and one
  Timeline mixed both. The NOC plane already separates by customer; the Broker plane did not, and
  two customers' private ranges could not both contain 10.0.0.1.
- **Decision** (migration `0047_brokers.sql`): a **broker** is one monitored network owned by one
  customer (`organization`); a customer may have several. An element is **(broker, address)**
  (`UNIQUE (broker_id, ip)`). The **Default broker** (id 1, ranges-only, never switched off) holds
  everything from before and every trap no other broker claims. `situation`, `maintenance_window`
  (NULL: not tied to one), `edge`, `episode_pair`, `decider_setting`, `league_decision`,
  `model_version` and `search_run` carry the broker.
- **Decision**: how a trap arrives is chosen when the broker is created and never changes:
  **own port + ranges** (the default; its own UDP port on this server, repeated addresses allowed
  there; its ranges claim sources on the standard port), **remote proxy** (below), **ranges only**
  (the standard port, by source; addresses may not repeat). The same range in two brokers is
  refused; a narrower one wins over a wider one (longest prefix), as in routing.
- **Decision** (`ingest/records.py`, `worker.py`, `brokerports.py`): the spool says how a trap
  arrived — `R` (the standard port, as before), `P | port | R` (a broker's own port), `X | broker |
  R` (its proxy). The broker ports are bound in the main process and handed to the ingest process;
  a change of ports starts it again with every socket still open, so a datagram that arrives during
  the change waits in the kernel (201 of 201 in the test). A port that cannot be opened is a
  warning, retried every two seconds (`engine/operate/listening.py`).
- **Decision** (`engine/operate/routing.py`): which broker a trap belongs to is one pure decision
  over an immutable snapshot — its proxy, else its port, else the longest prefix, else the Default —
  rebuilt at the reload point like the maintenance-window index: no query and no lock per trap.
- **Decision** (`ingest/forwarder.py`, `python -m netcorenoc proxy`; `api/routes/broker_ingest.py`):
  the **remote proxy** receives in the customer's network, writes each trap to its own spool before
  anything else, and forwards numbered batches over HTTPS to `POST /api/brokers/ingest`, moving its
  cursor only when the server answered that the batch is durable — fsynced through the ingest
  process, the spool's one writer. Numbers are the proxy spool's; a batch sent again is recognised
  (`proxy_seq`) and not spooled twice; a reinstalled proxy starts a new **stream**. Every minute
  with nothing to send it says it is alive (an empty batch), as a Zabbix proxy's heartbeat does.
- **Decision** (security): the proxy's token is its identity and names one broker: 256 random bits,
  shown once, kept only as its SHA-256 and compared against every proxy broker's in constant time
  without stopping at the first match. The door is in `rbac.PUBLIC_ROUTES` for that reason, bounded
  per address, with failed tokens far more tightly; every record must be a plain `R` record that
  parses, so a proxy cannot claim a port or another broker. The proxy reads its token from a file
  or the environment, never the command line, and sends it only over HTTPS (or to loopback).
- **Decision** (`api/routes/brokers.py`): admins add, change, switch off, remove (only while it
  has received nothing) and move elements between brokers; each is a `config.change` audit row,
  and a proxy token a `token.create` row with its last four characters. The engine reloads in the
  same transaction, so a new broker has its lane and its port before its first trap.
- **Reason**: separate networks are separate evidence. Zabbix separates monitored networks by
  proxy, and so does this appliance — in the three ways a network actually reaches a NOC.

## 495. One lane per broker: its correlation, its learning, its decider, its judge (unreleased)

- **Decision** (`engine/operate/lanes.py`): each broker has its own **lane** — the correlation
  window, recall, episodes and grouping; the learned class and element affinities; the lead
  precedence; the decider (`ScorerLifecycleMixin`, per lane) with the challengers' live shadow. So
  **no situation spans two brokers**, and each broker's grouping is what it would be alone (tested:
  the same fibre cut in two networks with the same addresses forms the same situations in each).
- **Decision**: shared on purpose — the trap catalogue (classes, names, severities, raise/clear
  pairs, state clears: every lane's `Learner` holds the Default's), the packaged league and its
  offline scorecards, the fail-safe formula, autonomy settings, the receiver, users and the audit.
- **Decision** (`engine/operate/league_loop.py`, `engine/model/site_labels.py`, `site_search.py`):
  the judge ranks the league **per broker on that broker's labels**; an admin may pin a member
  **for one broker** (`POST /api/decider` with `broker_id`) — model A in one network, model B in
  another; a site search trains on one broker's labels for it. `GET /api/decider`, `/api/judge`
  and `/api/search` take `broker_id`.
- **Decision** (`api/routes/lifecycle.py`): a manual merge of situations from two brokers is a 409.
- **Reason**: the precision lost when two networks taught each other is the reason for brokers;
  what a network does not own (the vocabulary of its traps) is still learned once.

## 496. A broker's screens read that network alone; a person may be limited to brokers (unreleased)

- **Decision** (`api/broker_view.py`, `crosscutting/shaping/scope.py:within`): `broker_id` on
  `/api/stats`, `/graph`, `/situations`, `/timeline`, `/entities`, `/inventory`, `/events`,
  `/activity/*` and the maintenance list narrows the caller's scope to that broker's elements — a
  **view, never a grant**: what is kept is what the principal could already see, through the same
  predicate every read already applies. The map filters by element id, never by address (two
  brokers may reuse one), and its edges are the broker's own.
- **Decision**: the visibility selector **`broker:<id>`** names every element of a broker, beside
  `ne:`, addresses, CIDRs and globs; an address selector matches that address in every broker. Its
  input stays admin-written (F35): only an admin creates a broker or moves an element. `GET
  /api/brokers` is scoped: a person limited to some brokers is shown those, counted over their own
  elements.
- **Decision** (maintenance): the list stays general, with a broker filter (the windows for it and
  the windows over its elements); a window may be created **for a broker**, and then covers that
  network's hosts only (a 422 names an element of another).
- **Reason**: Grafana's "All" variable over one set of panels, and a person's view as narrow as
  their customer's networks.

## 497. The console: a Brokers section, each network's screens inside it (unreleased)

- **Decision** (`registry.js`, `sidebar.js`, `brokers.js`): the Broker plane's sidebar is
  *Operations* (Overview, Situations, Trap catalogue, Maintenance), **Brokers** (All brokers, then
  each broker; under the open one its Network graph, Timeline, Entities, Maintenance and Learning)
  and *Administer*. Network graph, Timeline, Entities, Learning and the Judge exist only inside a
  broker; *Evidence* is gone with them.
- **Decision** (`views/brokers.js`, `parts/brokerwizard.js`, `brokerhome.js`): *All brokers* lists
  each like Zabbix's proxies — how its traps arrive, whether they are arriving (listening, its
  proxy's last batch, or why not), elements, live situations, last trap. Adding one is three steps:
  how its traps arrive (own port + ranges preselected), its network, review; a proxy's token and the
  command that starts the proxy are shown once. A broker's page says how to send it traps, holds an
  admin's changes, and leads to its five screens.
- **Decision** (`views/parts/brokerpick.js`, `heading.js`): the Overview has **All brokers / one
  broker** at its heading's right, in the address (`?broker=`); Situations has the same filter and
  names each situation's broker. The live stream follows the broker of the address
  (`brokers.brokerOfRoute`), and an answer for a broker no longer chosen is dropped.
- **Decision** (`parts/brokerlearn.js`): a broker's Learning is four tabs — To judge, Models (its
  decider and pin), Judge, Site training. Settings offers Models and Site training only while one
  network is monitored; the old addresses (`#/graph`, `#/promotion`, …) open the screen inside the
  broker of what they name, and with one network show it as it always was.
- **Decision**: People & access → Visibility shows `broker:<id>` in its examples and lists each
  broker's id.
- **Reason**: the owner's request (2026-11-22), with Grafana's dashboard variable and Zabbix's
  proxy list as the patterns: a network is a place you go into, not a filter you remember to set.

## 498. What the broker soak found (unreleased)

- **Context**: five networks run together for hours on one appliance — a large ISP core of 3 000
  routers with storms of 600 at once on its own port, two regions of one ISP sharing one private
  plan, a small ISP behind a remote proxy, a corporate range on the standard port, unclaimed
  sources — with the appliance stopped for two minutes mid-run while the proxy kept receiving.
- **Decision**: a broker's own read returns its counts (`store.broker`): without them its page said
  0 elements and offered *Remove* on a broker that had received traps (the server refused it).
- **Decision**: the Overview and the busiest-assets panel drop an answer for a broker no longer
  chosen: an *All brokers* read still in flight overwrote the chosen broker's chart.
- **Decision**: the sidebar's *Situations* count is every broker's while a broker's screens are
  open (the stream then follows that broker).
- **Reason**: found in a browser against the soak's appliance; each is the kind of disagreement
  between two numbers on one screen that makes an operator stop trusting both.
- **Decision** (F158): a stop is bounded by the process itself. The first `SIGTERM`/`SIGINT` arms a
  60 s watchdog (`faulthandler.dump_traceback_later`, a C thread that fires even when the event
  loop or a lock is what is stuck) and starts the graceful stop; past the limit every thread's stack
  goes to stderr and the process exits 1, releasing the schema's lock. A second signal does both at
  once. The compose file gives the container 75 s (`stop_grace_period`): Docker's default 10 s cut
  the drain and the final maintenance pass, which take about 15 s under a storm.
- **Decision** (F158): a cancelled `executemany` on the writer runs to its end before the writer is
  used again (`store/db.py`); the caller's cancellation still stands. Requests still in flight at a stop are
  cancelled by uvicorn after 3 s (`HTTP_STOP_S`), inside the 5 s the stop gives the server, so its
  shutdown finishes; a proxy's cancelled batch is sent again.
- **Reason**: in the soak, a `SIGTERM` after an hour of storms closed the HTTP port within seconds
  but the process never exited; it held the schema's lock for 55 minutes and the restart was
  refused. Reproduced, the writer was mid-`executemany` (the varbind profiles' flush) and waiting
  on the client: asyncpg cancelled mid-pipeline stops sending, and every later statement waited.
  The runner's steps are each bounded (§A.5) only if the writer answers; the watchdog keeps the
  promise for whatever else may not, and its dump names it.

## 499. A person may be limited to customers: their brokers and their side of the NOC (unreleased)

- **Context**: one appliance serves several customers, each with brokers and a NOC book. A person
  made for one of them — "Claro - viewer", or an editor who works Claro's cases — must see Claro
  and nothing of any other customer, in the Broker plane and in the NOC alike, and an admin must be
  able to say so when the person is made.
- **Decision**: the visibility policy takes a sixth selector, **`org:<id>`**: every element the
  customer owns (`ne.organization_id`), in every broker. A resolved scope now carries the
  customers it reaches — those it names and the owners of the elements it sees (`Scope.orgs`) —
  and those it names (`named_orgs`), whose every broker it lists even before the first trap.
- **Decision**: the NOC's customer records follow `Scope.orgs`: the customer list and book, its
  documents, circuits and email settings; its **routines** (a shared routine stays everyone's, its
  runs on other customers' cases are hidden); its **credentials** — a limited custodian holds its
  customers' and never a shared one (an AI provider's key), files new ones under one of them, and
  an agent token limited the same way leases only those; an **agent's runs and cases** are shown
  for the caller's cases only. A record out of reach is the same 404 as one that does not exist.
- **Decision**: People & access gains a **Customers** tab — every customer, or only these — written
  as `org:` selectors in that person's entry of the visibility policy (`POST /api/scope/subject`,
  admin): a new version of the whole policy, audited, reversible. A new account is limited **in the
  same commit** that makes it, so "Claro - viewer" never exists unlimited. An admin is never
  limited, so narrowing one is refused; the list shows each person's customers.
- **Reason (F35)**: every input the resolver reads stays admin- or engine-written:
  `ne.organization_id` is set by the engine on discovery (the broker's customer) and by admin-only
  routes (`organizations.write`, `brokers.write`). A selector a viewer could influence would make
  them the author of their own scope.
- **Not tenant isolation**: correlation still learns per broker; the policy decides what a person
  is shown, as it did (ADR #366).

## 500. A case's email is written and answered on its feed (unreleased)

- **Context**: the NOC emails a customer about a case — a technician must visit, which day suits
  you? — the customer answers with two dates, and whoever picks the case up next answers that
  message. A customer's Email tab held default recipients and emailed every customer update to
  them; the owner asked for the recipients on each email instead, a reply that goes to the right
  people without retyping them, and the agents able to do all of it through MCP.
- **Decision**: the customer's **Email tab is the server side only** — which SMTP credential sends
  and as whom, which IMAP mailbox replies are read from, a test to any address, and the log.
- **Decision**: a case's feed has two modes, **Feed post** and **Send email**. An email has its own
  To, Cc and Bcc, a subject that always keeps the case's tag, and a body written in an editor
  (bold, italic, underline, size, lists, links). It leaves through the customer's SMTP credential
  (else the appliance's server), threaded under the message it answers, and is kept whole
  (`noc_case_mail`, migration 0048) and shown on the feed (`kind` ``email``) — sent or not. Blind
  copies go on the envelope only and are shown to who works cases.
- **Decision**: **Reply** and **Reply all** on an email of the feed ask the server for the draft:
  the sender (or, for ours, the same To), everyone else on it but our own address, `Re:` once, and
  the original quoted. A customer's email lands on the feed as theirs and, on a pending case, puts
  it back in the queue (ADR #481, unchanged); the addresses the NOC has written to on a customer's
  cases are now among those a reply may come from.
- **Decision**: **sending the customer update no longer emails it**: posting the update and
  emailing it are two steps (*Email the customer update* drafts it, to whom the case's last message
  went), so nobody is emailed by a side effect.
- **Decision (MCP)**: `noc_case_email_draft` and `noc_send_case_email` (with `reply_to` and
  `reply_all`, `to` left empty) — and the agents' guide says when to use them.
- **Reason (security)**: the editor sends a **document**, never HTML: `engine/noc/richtext.py`
  validates it (a link is `http(s)` or `mailto`, a size one of three) and writes the email's HTML
  with every text escaped, and the console draws the same document as elements, so the console
  still has no `innerHTML` (ADR #175). A customer's email is shown as text, quotes cut, as before.


## 501. Routines on each customer's page, and every version a routine had (unreleased)

- **Context**: routines (ADR #492) are each customer's troubleshooting — the checks an agent runs
  in one call (`noc_run_playbook`) instead of leasing a credential and typing commands. The owner
  asked for them beside the customer's book (Instructions, Workbook, Additional docs, Circuits,
  Access, Email), and for trees "the models improve over time". An edit overwrote the tree: only a
  counter said it had changed, so nobody could tell what an agent changed, why, or whether the
  change helped.
- **Decision**: a customer's page gains **Routines**: its own routines and the shared ones that
  also run on its cases, each opened as its tree, its runs and its versions; a lead writes a new
  one for that customer from there. The screen is a lead's, as Routines is (ADR #470).
- **Decision**: **every version is kept whole** (`noc_playbook_version`, migration 0049) with who
  wrote it, when, and a one-line `note` — what changed and why ("ping before SSH: case 41 was a
  dead path"). A routine's page lists its versions with how each one's runs ended (runs already
  record the version they ran), and opens an earlier one's tree; *Start an edit from it* is how a
  version is restored — as a new version, so the history only grows.
- **Decision (MCP)**: `noc_update_playbook` takes `note`; `noc_get_playbook` returns the versions
  and how each fared; `noc_get_playbook_version` reads an earlier tree. The agents' guide: a routine
  that ran on your case and missed — wrong advice, or a check it lacked found the cause — is
  improved with the whole tree and a note naming the case.
- **Reason (security)**: an earlier version is read under the same rules as the routine itself, and
  under its own: a version above the caller's tier, or for a customer the caller does not serve, is
  the 404 of one that does not exist — a routine moved from Claro to every customer does not show
  Claro's old tree to Vivo. Versions are append-only, like the runs they explain.

## 502. The NOC's Overview is its set-up pictures until the first case (unreleased)

- **Context**: the Broker's Overview is three pictures of what to do until its first trap, and the
  overview itself from then on (ADR #483). The NOC's showed its three set-up panels (ADR #490)
  above an overview of empty tiles, and the panels left as soon as every step was done — so a NOC
  set up but without a case showed zeros, and one with a case but not set up showed both. The owner
  asked for the Broker's behaviour.
- **Decision**: until the first case reaches the NOC, the three panels are the whole screen, set
  up or not; set up, they say so ("Ready — waiting for the first case") and the third step is the
  one to do. From the first case, the overview alone. A reader who is not shown people and agents
  (below editor) sees "No case yet" instead of the panels.
- **Reason**: the same first case ends the panels for everyone (ADR #491), so the screen never
  shows a set-up checklist and live counts together.

## 503. Maintenance opens on a board of every broker's planned work (unreleased)

- **Context**: the Maintenance tab holds every broker's windows (ADR #496) but showed one list of
  the next 5, 10 or 20: nothing said how much planned work there is, where, or whether any of it
  needs someone now. The owner asked for an overview, with more detail, that still lets a window be
  made for one broker.
- **Decision**: the screen opens on a **board** above the list: four tiles — what runs now and over
  how many hosts, what starts in the next 24 hours (and the week), what waits for a confirmation
  and when the first one lapses, what the last 7 days ended with (and how many expired
  unconfirmed); **by broker**, one row per network with its own **Schedule**, which opens the form
  fixed to that broker; and **the next seven days** as one bar per window with a line at now.
  Inside a broker, the same board for that broker alone. The list below is D7's, unchanged.
- **Decision**: the board reads the list route the rows read — every live window by status, and
  what ended or expired since a week ago (on the hour) — so no route is added, a viewer sees a
  redacted window's existence and timing as on the rows, and a failed read is a dash and a line,
  never a screen that does not load (the list is read on its own).
- **Reason**: the counts a lead acts on — something running, something to confirm before it
  lapses, two windows on one network the same night — are seen before the list is read.

## 505. What a Gemini agent found in the lab: busy providers, keys, the live list (unreleased)

- **Context**: the owner asked for the NOC to be worked by an agent of another make, supervised in
  a real browser, on the free tier of Google AI Studio (`gemini-flash-lite-latest`). The lab's
  owner connected the key, hired the agent and opened a case from the Broker as a person would.
- **Finding → decision (resilience)**: halfway through its first case the provider answered
  **HTTP 503 "high demand"** and the run ended with the case taken and nothing written to the
  customer. A chat turn the provider refuses because it is busy — 429 and 5xx — is now asked
  again after 2, 6 and 15 seconds (the provider's own `Retry-After` wins, capped at 30 s); a
  refusal of the request itself (4xx) is raised at once, as before. The refusal Gemini sends as a
  list of one error now reads as its sentence, not as a Python structure.
- **Finding → decision (keys)**: AI Studio's newer keys begin with `AQ.`; the form said a working
  key "does not" look like Google's. A provider's key hint may name alternatives ("AIza or AQ.").
  And with one key for the chosen provider, the hiring form now chooses it instead of asking.
- **Finding → decision (the live list)**: on an appliance that resolves a lot, the header counted
  49 new situations and the New tab said the network was quiet: the stream carried the 50 latest
  situations of every state, and the resolved ones had pushed the older new ones out. It now
  carries the 50 latest of **each** live state (new, pending, open) and the 50 latest of all; and
  a link to a situation outside that window shows its card from the detail it opened (F97).
- **Finding → decision (the email editor)**: a bulleted list typed in the feed's editor reached
  the customer as one paragraph, its items run together: Chromium makes a list inside the line's
  `<div>`, and the editor's reader flattened every `<div>`. A block container is now walked, so a
  list stays a list (the DOM harness learned `nodeName` and `nodeValue` to test it).
- **Finding → decision (threading)**: the agent's Reply all named the first message twice in
  `References` — the customer's client named it in both `References` and `In-Reply-To`, and both
  were kept. A reply's chain is read oldest first, each message once, its parent last.
- **Reason**: each was met by doing the owner's work in the owner's way; each is a test now.

## 504. The console's files by plane: the stylesheet in parts, the screens in folders (unreleased)

- **Context**: `ui/style.css` had grown to five thousand lines in one file, and `ui/app/views/`
  held every screen of the Broker, the NOC and the console's administration side by side, with a
  hundred of their parts in one `parts/` folder. The owner asked for the UI folder organised by
  good practice.
- **Decision (styles)**: `ui/styles/<area>/<topic>.css` — `core/` (tokens and themes, base, the
  shell, charts, shared components, panels, sign-in, the three widths, section marks), `broker/`,
  `noc/` and `admin/` — cut from the old file **at its own section marks**, so each sheet is a
  contiguous run of it. `index.html` links them in the old order, which keeps the cascade byte for
  byte what it was: a rule wins or loses to exactly the rules it did. Each sheet is in
  `STATIC_ASSETS` (nothing is served from a directory, ADR #175). The guards that read "the
  stylesheet" read all of them in that order (`tests/support/uicss.py`).
- **Decision (screens)**: `ui/app/views/{broker,noc,admin}/` hold each plane's screens, and each
  plane's `parts/` its components; a part two planes use lives with the one that owns it and is
  imported across. Every relative import was re-resolved by a script, the files moved with
  `git mv` (history kept), and every literal path naming one — the static allowlist, the public
  paths, the tests, the living docs — rewritten; the historical records (this log, the findings,
  the changelog) keep the paths they cited. The core modules (`app/*.js`: the DOM, the API client,
  the router, the widgets) stay where every screen reaches them.
- **Not done, deliberately**: no `@import` (it chains requests and a guard refuses it), no build
  step (ADR #175), no module renamed: a path moved, a name did not.

## 506. A resolved situation is history; a card shows what the operator just changed (unreleased)

- **Context**: the owner's review of Situations found four faults. (1) After *Confirm grouping* a
  card under the Open tab still offered Confirm grouping, until a reload some thirty seconds later.
  (2) *How sure are you?* would not move to 100%. (3) After a New situation was merged into an Open
  one, the Open one was listed under New. (4) **Grave**: a situation resolved by *Clear all active*
  offered *Clear all 10 active* again once the same alarms were raised into a new situation — and
  pressing it hand-cleared the new situation's alarms.
- **Cause (4)**: an alarm is one row per (element, class, instance), re-activated when the element
  raises it again, and `situation_alarm` keeps the resolved situation's membership as history. So
  one alarm is a member of the resolved situation and of the live one it re-raised into; the bulk
  clear derived its set from membership alone, and `situation_of_alarm` picked either one.
- **Decision (4)**: a resolved situation is the record, not something to operate. The bulk clear
  answers **409** for it; a situation **holds** a member when it is the live one that has it,
  newest first, and a resolved one only when nothing live does (`situation_of_alarm`,
  `held_member_ids`, one rule); the bulk clear of a live situation reaches only the members it
  holds; a single clear is recorded on — and can resolve — the situation that holds the alarm. The
  detail names that holder per member (`held_by`), so a resolved card says *active in* that
  situation rather than *active*, and offers no clear, no mark and no restructure. Its name stays editable: a name
  is a label for the record.
- **Cause and decision (1)**: an expanded card is **held** (ADR #173) — and *Confirm grouping* was
  the one gesture that did not re-read it, so the card kept the New payload while the list moved it
  to Open. The Confirm re-reads the card, as every other gesture did; choosing a tab re-reads every
  open card once, so no list shows a payload from before the operator's last act.
- **Cause and decision (3)**: a merge into an Open situation links to it, and the link pinned it
  into the tab the operator was on. A link now opens the situation in **its own state's tab**
  (and re-reads a card already open there, whose payload predated the merge).
- **Decision (2)**: the slider steps in whole percent (0-100, step 5) and the gesture carries the
  fraction. A fractional step (`max=1 step=0.05`) is rounded by each browser engine its own way;
  an integer step reaches its maximum in every one. Chromium reached 100% before and after.
- **Reason**: every gesture on a situation is now on the situation that holds what it touches, and
  a card says what is true after the operator's own act, not before it.

## 507. The Default customer: every broker points to exactly one NOC customer (unreleased)

- **Context**: a broker has always belonged to one organization (`broker.organization_id`), and the
  Default broker to the default organization — but that organization was no customer of the NOC:
  its cases had no book to open, it was not listed under Customers, and its broker's edit screen
  offered "Default organization". The owner asked for a **Default** customer from the first boot,
  renamed at will, so that every broker — ten of them may share two customers — points to one.
- **Decision**: the default organization **is** the Default customer. Migration `0050` renames
  "Default organization" to "Default" where nobody renamed it; the NOC lists it first, opens its
  book from a case, emails it, and refuses to end it (409, "rename it instead"). A customer is
  renamed in place (`POST /api/organizations/{id}/name`, admin, audited; its handle stays).
- **Decision**: a fresh appliance writes one example of each part of the Default customer's book —
  instructions, a work contact, an additional document and a circuit — by `system:example`, in the
  first boot's transaction and only when that book is wholly empty; an upgraded appliance is never
  touched (`engine/noc/samples.py`).
- **Decision (the customer's page)**: the workbook is the **Work Contact**; the page names the
  brokers that point to the customer; **Access**, **Email** and **Routines** — what the NOC
  operates by — are three cards above the other tabs, each saying what it holds. Access is for the
  customer's **hosts** only (SSH, SNMP, Telnet, SFTP, an API) and opens on a banner that says so:
  sealed in the vault, leased to agents as a token, never shown to them. A circuit can be
  **cloned**: a new one with every field and hop, its name marked as a copy.
- **Decision (a broker's page)**: the edit form has three groups — the broker, its NOC customer
  (with what that means), how its traps arrive — each field with its label above and one line
  below; the read view names the customer, linked.

## 508. A person reaches brokers and NOC customers separately; one super admin reaches everything (unreleased)

- **Context**: ADR #499 limited a person by customer, which gave them that customer on both planes
  at once, and never limited an admin. The owner asked for the brokers and the NOC customers to be
  given separately — a person may watch brokers and have no NOC, or work a customer's NOC and see
  none of its brokers — for viewers, editors **and admins** alike, with at least one account that
  always reaches everything and cannot be limited, even by itself.
- **Decision (two planes)**: a person's entry in the visibility policy now holds `broker:*` or
  `broker:<id>` (the Broker plane) and `noc:*`, `noc:<id>` or `noc:none` (the NOC plane). The
  resolved scope carries the NOC's own view (`Scope.noc`: the customers given and every element
  they own); **every `/api/noc/` route is decided by it**, chosen by the perimeter from the route
  being served — one place, which no route can forget. An entry without a `noc:` selector keeps
  the old meaning (#499). `/api/me` says which planes a person has, and the console shows only
  those.
- **Decision (limited admins)**: an admin may be limited by its own entry (never a role-wide one).
  A limited admin loses every **estate-wide** capability (`rbac.ESTATE_ADMIN`): people and their
  access, the visibility and capability policies, tokens, settings, the audit log, quarantine,
  customers and brokers themselves, the vault's grants, the agents and their keys, and the
  correlation's models — so it administers its own brokers and customers and can never widen its
  own reach.
- **Decision (the super admin)**: `app_user.is_owner` — the first admin of a fresh appliance, the
  first enabled admin of an upgraded one. Never scoped (`scope_for` answers before any policy), and
  every path that would limit, demote or delete it is refused with the reason; the database holds
  that it stays an **enabled admin** as a constraint. People & access shows it with a crown and
  says why nothing on its "Brokers & customers" tab can change.
- **Not tenant isolation**: correlation still learns per broker (ADR #366); this decides what a
  person is shown and may act on.

## 509. An agent's Markdown is drawn; the agent's page forecasts its month (unreleased)

- **Context**: models answer in Markdown, and an agent's last run and its feed posts showed
  `## Findings` and `**down**` as symbols. The agent's page showed this month's spend twice.
- **Decision**: `ui/app/markdown.js` draws the part of CommonMark an answer uses — headings,
  paragraphs, bold, italic, inline and fenced code, lists, quotes, a rule, links — as elements built
  through Preact: never `innerHTML`, no HTML passes through, a link only when `http(s)` or
  `mailto` and opened without a referrer. Run summaries and agents' feed posts use it.
- **Decision**: the side panel is the **month's forecast** at today's pace — the spend so far per
  day times the month's days — against the budget, with the day the budget would be reached; the
  strip above keeps what was spent so far.

## 510. Email set up in steps; Outlook.com signs in with Microsoft (unreleased)

- **Context**: the owner could not send from a personal Outlook account: the console said the
  password was wrong and to use an app password. Microsoft no longer accepts a password — an app
  password neither — for SMTP or IMAP on Outlook.com and Hotmail: it answers `535 5.7.139 basic
  authentication is disabled`, and `smtp-mail.outlook.com` and `smtp.office365.com` answer alike.
  Gmail, Yahoo and iCloud still take an app password. The owner also asked for the email setup in
  steps, as Maintenance is — provider, account, test, save, each step validated — and for a
  customer's email to keep its own login on its Email tab rather than in Access.
- **Decision (Microsoft's sign-in)**: OAuth 2.0 with Microsoft's **device code** flow
  (`crosscutting/mailauth.py`): the console shows a code and `microsoft.com/devicelogin`, the
  mailbox's owner approves on any device, and the appliance polls — no redirect has to reach it,
  so it works behind NAT. It needs the application (client) ID of the owner's own Microsoft Entra
  registration (personal accounts allowed, public client flows on, `SMTP.Send` and
  `IMAP.AccessAsUser.All`). Sending presents a fresh access token as `XOAUTH2` (SMTP and IMAP);
  a refresh token Microsoft rotates is stored. The sign-in belongs to whoever started it
  (`api/signin_flows.py`); the device code and the tokens stay in the server and reach storage
  only when the settings are saved — sealed, never returned, logged or audited.
- **Decision (the providers)**: *Outlook.com / Hotmail / Live* (`smtp-mail.outlook.com`, Microsoft's
  sign-in only) is its own choice beside *Microsoft 365* (sign-in, or a password while the tenant
  allows it); each provider carries the steps to its app password. A refused sign-in says what it
  means — 5.7.139 names Microsoft's sign-in — instead of calling the password wrong.
- **Decision (test before save)**: `POST /api/email/test` takes the draft the wizard is about to
  save, and a customer's `POST …/mail/try` sends a test and signs in to its inbox, storing
  nothing. `POST …/mail/account` keeps a customer's mailbox: its login sealed in the **vault** as the
  customer's SMTP (and IMAP) credential — the same box, custodians only, every act audited — and
  its email settings pointed at them. Access lists host credentials only.

## 511. A broker is removed after a step-up, and kept as removed (unreleased)

- **Context**: removing an empty broker answered "internal error". As soon as a broker exists its
  lane appends its decider's mode and its league's decisions, and those tables are append-only: the
  broker's row could not be deleted under them. The owner also asked that removing a broker, and
  issuing a proxy a new token, ask first and then for the password and the authenticator code.
- **Decision**: a broker that never received anything — no element, situation or window — is
  **removed**, not deleted (migration **0051**): its row stays, switched off, with who removed it
  and when; nothing lists or routes to it, its proxy's token is replaced by a digest nobody holds,
  and its name, slug and port are unique among the brokers that exist only, so they are free
  again. A broker with history is switched off instead, as before; its page says what it holds.
- **Decision (step-up)**: `POST /api/brokers/{id}/delete` and `POST /api/brokers/{id}/token` take
  the person's username, password and current authenticator code (`api/stepup_gate.py`, split from
  the vault's gate for both planes); a refusal is audited before it is answered. The console asks
  the question in plain words first, then the step-up (`brokeradmin.js`). Both stay `brokers.write`,
  which a limited admin does not hold (#508).

## 512. The proxy: its own folder, one file to install, a test of every step (unreleased)

- **Context**: installing a broker's proxy meant installing the whole appliance and a command with
  no log, no way to tell what blocks it and nothing to show the integration works. Zabbix's proxy
  is installed alone from a package, keeps a buffer, logs, and shows on the server when it last
  called and what it holds.
- **Decision**: everything the proxy is lives in `src/netcorenoc/proxy/` — its code (the Python
  standard library only), its installers, its systemd unit, a Dockerfile, a sample configuration
  and its guide (`README.md`). The appliance serves it at `/proxy/` as **one file**,
  `netcorenoc-proxy.pyz` (a zip application built from the appliance's own modules, byte-stable),
  with `SHA256SUMS` the installers verify. These are public: code and documents, no secret.
- **Decision (operating it)**: one INI file (`proxy.conf`); a rotated log file; a status file the
  running proxy rewrites every 5 s; `netcorenoc-proxy test` checks, in the order a trap travels,
  the configuration, the token file's permissions, DNS, TCP, TLS, the token (a **probe** the
  broker's page shows by its identifier — never counted as a batch), the local listener (a probe
  datagram never forwarded as a trap) and the buffer, each failure with what to do; `status` prints
  the counters. Its heartbeat reports the traps waiting on its disk, the ones it dropped and its host
  (migration 0051), which the broker's page shows beside its install tabs (Linux, Windows, Docker).
- **Consequence**: the Linux installer runs it as its own user with one capability (UDP 162) under a
  hardened unit; the Windows installer as a scheduled task with a firewall rule. The buffer is the
  same durable spool as the appliance's, portable to Windows.

## 513. The people list is a table (unreleased)

- **Decision**: People & access lists people under a header in five aligned columns — person,
  role, what they reach (brokers and NOC customers as two chips, or the super admin's crown),
  two-factor, added — and folds the reach under the name on a phone (`peoplelist.js`).

## 514. Autonomy is each broker's own (unreleased)

- **Context**: Settings showed one Autonomy for every network, while each broker already has its own
  decider and judge (#495): a grade switched on for one customer's network acted on all of them.
- **Decision**: a setting row per broker (migration 0051 copies the one setting every broker had to
  each); the sweep runs broker by broker on that broker's situations, verdicts and floor, and
  suspends that broker alone. Brokers → a broker → Learning → **Autonomy**; Settings keeps the tab
  only while there is one broker. The top bar says whether autonomy acts in any broker; the kill
  switch stops it in every one.
- **Not yet**: SNMP acceptance (versions, communities, SNMPv3 users) is still the receiver's, for
  every broker: it is decided in the decoder, before a standard-port trap's broker is known. Each
  broker choosing which of the appliance's communities and users it accepts, enforced once the
  broker is resolved, is the next step.

## 515. An AI agent serves its customers, and reads what a person released (unreleased)

- **Context**: telecom regulation and demanding customers ask that an AI agent never see another
  provider, and see of its own customer only what it needs.
- **Decision (customers)**: an agent is hired for every customer or only some. Its customers are kept
  in its row, which routing reads — a case goes only to an agent serving its customer, on the way in,
  up the chain and by hand — and as its token's `org:` entry in the visibility policy, which every
  route it calls already enforces, written in the same transaction (`api/agent_scope.py`).
- **Decision (release)**: a customer's contacts, documents and circuits are each **closed to agents**
  until a person working cases opens that item (`POST /api/noc/customers/{id}/release`, audited
  `noc.customer.release`); closed, the item does not exist for an agent. An agent can never open one.
  What existed before migration 0051 starts closed: privacy is the default.
- **The hire form** keeps a summary of the agent beside it, filling the right of a wide screen.

## 516. Quarantine is a triage; System is in sections (unreleased)

- **Quarantine** groups the refused datagrams of the last hour, day or week by source and reason,
  each reason in words with what to do and the screen that fixes it (`api/quarantine_view.py`,
  `GET /api/quarantine/summary`, audited like the list).
- **Settings → System** is four sections beside a side navigation — General, Data retention,
  Guarantees, Restart (`parts/system.js`) — instead of one long page.

## 517. A case names its customer; a credential reads as a record page (unreleased)

- **Decision**: every case carries the customer its broker belongs to (and the broker): a column in
  the queue, a link in the case's heading. A credential in Access opens as a record page — its acts
  in the header, the reason its light shows, three cards (connection, access, custody), its leases
  and history, and deletion at its foot.

## 518. Mentions in a case's feed wake an agent and ring a person's bell (unreleased)

- **Context**: as in Salesforce's Chatter, the NOC and its customers name someone in a case's feed
  to have them look — a demanding customer names the agent; an agent names its manager.
- **Decision (writing)**: typing `@` in the composer lists who the post may mention
  (`GET /api/noc/cases/{sid}/mentionable`): the working agents that serve the case's customer, and
  every enabled person for a reader who may be shown people. The pick is written as `@[Name]`
  followed by its kind and id in parentheses (`agent:3`, `user:7`) and drawn as a chip. A viewer
  (who is not shown people, #402) is offered agents as "NOC agent" only and may not mention a
  person (403). An id that names
  nobody is refused before anything is written; at most ten per post.
- **Decision (agent)**: a mention wakes a working agent that serves the case's customer — a run of
  trigger `mention`, coalesced as every wake-up is — whose first message says to read the post and
  check its claims on the devices before repeating them. A paused agent, or one serving other
  customers, is not woken, and the post's answer says why.
- **Decision (person)**: a mention is a row under the bell (`noc_notification`, migration 0051)
  until read (`GET /api/me/mentions`, `POST /api/me/mentions/read`); never the author's own. The
  list shows only mentions on cases the reader's scope opens and posts they may read, so a mention
  never discloses a case.

## 519. An agent that advises: the supervisor helps Tier 1 and never does its work (unreleased)

- **Context**: the owner wants a Tier 2 supervisor (a stronger model) above a Tier 1 agent that
  helps it — and never takes the case or does Tier 1's work.
- **Decision**: an agent may be hired to **advise** (`advises`, migration 0051). It is never an
  entry agent (a CHECK and a 400), a case is never routed to it (409), and an escalation climbs past
  it to the next manager or the NOC team, waking it (trigger `escalation`) with a feed event "X was
  asked to advise". Its token is refused, at the perimeter (`api/advisor_gate.py`), every route that
  works a case — take, update, pending, release, resolve, customer update, email, delegate,
  escalate, open — and a lease or a command on a device; those tools are not offered to it (MCP
  `tools/list`, the appliance's own loop). It reads, posts and mentions (#518): its prompt says to
  advise the owner by name, say what to verify before believing a provider or a customer, and say
  nothing when the case is going well. An agent still holding cases cannot become an advisor (409).

## 520. A busy provider is waited for; a run it cut short is resumed (unreleased)

- **Context**: in the CaboHOC lab the Gemini free tier refused the sixteenth call of Tier 1's first
  run with HTTP 429 and "Please retry in 36s". The appliance's pauses (2, 6, 15 s, ADR #505) gave
  up first; the run failed, nothing woke the agent again, and the case sat taken, with no title and
  no customer update, until its escalation clock.
- **Decision (waiting)**: a rate limit (429) is waited out with longer pauses than a busy server —
  15, 30 and 60 s — and the wait the provider writes in its body (Google's `RetryInfo.retryDelay`,
  or "retry in Ns") counts as a `Retry-After`, capped at 90 s. A quota spent for the day (Google
  names a `...PerDay...` quota) is not waited for: the refusal says so at once.
- **Decision (resuming)**: a run that still could not finish — its provider still busy, an SDK's
  429/529, or out of turns — is queued again for the same agent and case (trigger `resume`,
  migration 0051's `not_before`), not before the pause, while the case is live, at most three times
  an hour per case; past that the run says why and escalation or a person takes over. The resumed
  run is told its last one was cut short and to carry on from its own posts on the feed.

## 521. The customer is told as the customer; a carrier is named as the carrier (unreleased)

- **Context**: in the CaboHOC lab the case's first messages were the agent's ticket to Zayo.
  The customer update's draft addressed "whoever the case's last message went to", and the agent's
  answer to the customer's complaint reached Zayo. Zayo's own reply then reached the feed as
  "Email from the customer", and the case went back to the queue because "the customer answered".
- **Decision (recipients)**: the customer update goes to the recipients the customer set for its
  updates; else to those of the case's last message without a carrier or a vendor of the
  customer's workbook; else to the customer's own people in it — never to a carrier
  (`custmail.update_recipients`). The agents' rules say a carrier's ticket is its own thread.
- **Decision (labels)**: an email from an address the workbook gives a carrier or a vendor reads
  "Email from Zayo, the carrier", its author "Zayo <repairs@zayo.example>"; the queue's reason is
  "An email answered it". The feed also shows a person's display name, not the username they sign
  in with, an agent's twice-escaped line breaks are restored, and the case's climb names whom it
  reaches ("Escalates to Atlas (Tier 3)") — the old label said one tier above the case.
- **Decision (nobody left waiting)**: a case whose situation clears while an agent holds it moves
  to "Validate resolution" and **wakes that agent** to confirm on the devices; an email, or a
  person's post, that arrives while it waits for validation wakes it too. And a wake-up about
  another case is a run of its own: wake-ups still coalesce, but only for the same case (or for
  none) — merged into a run about case 2, the lab's customer's mention on case 1 was lost.
- **Decision (the neighbouring case)**: an agent woken about a case is told of the other cases on
  the same devices, live or changed in the last day — the lab's customer reported alarms on a
  node a second case was about, and the agent, told only of its own, called them a transient.


## 522. A person limited to some customers is told about their networks alone (unreleased)

- **Context**: a lab user limited to two of four brokers saw, on the Overview and its top bar,
  every broker's name and autonomy state, every customer's name and size, every account's username,
  the Default broker's models (the judge and the decider fell back to broker 1 for anyone), and the
  appliance's own health — the receiver's counters, the host, the trap backlog, its warnings: every
  customer's traffic at once. Each read was declared `unscoped` because it names no element.
- **Decision (per broker)**: `/api/decider`, `/api/judge`, `/api/search` and `/api/autonomy` name a
  broker and are `scoped`: one the caller cannot see is the 404 of one that does not exist
  (`broker_view.require_broker`, the one answer to "which brokers does this person see"). The
  glance at autonomy, its warnings and the kill switch cover the brokers the caller sees. The
  Overview shows the models of the Default broker when the person sees it, else of their first.
- **Decision (the appliance)**: its health — the receiver, the host series, the pipeline, ingest
  gaps, operator warnings and notices — is an unrestricted reader's; `/api/stats` and the stream
  carry `appliance: false` for anyone else and the console hides those panels. The customers list
  and the people a post may name (`people_view`) narrow to those the caller shares a customer
  with; a mention is offered only of people who can open the case.

## 523. The tiers are filters: the lowest takes a case first, a critical one starts at Tier 2 (unreleased)

- **Context**: a new case went to any entry agent, whatever its tier, so a Tier 2 agent marked
  entry took minor cases beside Tier 1; and a case climbed the reporting chain to whoever was
  above, so a minor case reached Tier 4 and a Tier 1 agent reporting to Tier 3 skipped Tier 2.
- **Decision**: by priority, a start and a ceiling (`routing.START_TIER`, `CEILING_TIER`):
  minor and major start at Tier 1, critical at Tier 2; minor stops at Tier 2, major at Tier 3,
  critical at Tier 4. A queued case goes to the least loaded entry agent at the lowest tier from
  its start (for a critical one, anyone at Tier 2 and up when no entry agent is there) — none
  there, it waits for the people. A climb (its agent escalates, or its time runs out) goes to the
  next tier with someone at work — the holder's manager when the chart reaches it, else the least
  loaded there — never past the ceiling; past it, the NOC team. A case that turns critical while
  Tier 1 holds it climbs at the loop's next pass. Until it climbs a case is its tier's: a question
  for the tier above is a mention on the feed, not an escalation (the agents' rule 11 says so).

## 524. A closed case is frozen; a concluded case owes no next update (unreleased)

- **Context**: a closed case still took feed posts and its customer update could still be sent,
  so a record a customer may already have read could grow after the fact; and a resolved case's
  "Next update" milestone showed "—" as if the promise had lapsed.
- **Decision (frozen)**: every act on a closed case — a post, an email, the customer update,
  routing, a climb, a command naming it — is a 409 (`cases.ensure_not_frozen`); the case view
  says `frozen`, offers no action and nothing to post, and the console shows a lock line instead
  of a composer. Migration 0052 is the floor under that: the row is not updated and its feed,
  summaries and queue cycles take no new row. Closing writes its last event before the row
  freezes. Kept in the database as it was; deleting stays the retention's and a customer's end.
- **Decision (next update)**: once a case is in validate, resolved or closed, `kpi.cadence` says
  `concluded`: the milestone reads met ("No further update is owed") and is never overdue.

## 525. What belongs to one network is that broker's: Settings keeps the appliance's alone (unreleased)

- **Context**: Settings held Models, Autonomy and Site training beside System and Email, hidden only
  when there was more than one broker — so with one broker they looked global, and an admin had two
  places for the same thing. SNMP was one policy for every network although communities and
  SNMPv3 users are each customer's equipment's: narrowing one network narrowed all of them.
- **Decision (Settings)**: Settings is **System** and **Email** only. Models, Judge, Site training
  and Autonomy are Brokers → a broker → Learning; SNMP is Brokers → a broker → SNMP (admins). The
  old addresses open the matching broker screen (`?tab=snmp` the Default broker's); the top bar's
  autonomy mark opens the broker where autonomy acts, else where it stopped itself.
- **Decision (SNMP per broker)**: the Default broker's policy is the appliance's (`config.snmp`,
  `/api/snmp`); every other broker follows it until an admin gives it its own
  (`config.snmp.broker.<id>`; `GET/POST /api/brokers/{id}/snmp`, `POST …/snmp/follow`, admin-only,
  audited without secrets). Following by default keeps an install that narrowed SNMP before as
  narrow as it was. The decoder runs before the broker is known, so it accepts the **union**
  (`snmpconf.union`); the engine applies the broker's own part as soon as `lanes.resolve` names the
  broker (`engine/operate/snmp_gate.py`): version, community tag or SNMPv3 user, refused into
  Quarantine with the receiver's reasons and counted per broker. `TrapEvent.snmp` carries the
  version across the process boundary. Replay protection stays the Default broker's — one broker
  cannot switch off what every other relies on — and an SNMPv3 user name means one set of keys
  (a USM name selects the keys before the broker is known), so a clash is a 409.
- **Consequences**: a trap a broker refuses was decoded and then dropped, so its payload is not in
  Quarantine (the decoder kept none); the refusal names the source and the reason. Removing a
  broker removes its policy. One Python line in `engine.py` (`lanes.admit`), inside its ceiling.

## 526. Settings → System reads as Paperclip's settings: cards of rows, one save bar (unreleased)

- **Context**: System was four long panels of prose, a three-column table per value and one form
  whose save button sat under the text — correct, and hard to use: the classes were a legend to
  learn, the cost of a value was a paragraph, and nothing said a change was not saved yet.
- **Decision**: the sections keep their order and their address (`?tab=system&section=general|
  retention|guarantees|restart`). Each is built from `views/admin/parts/setrows.js`: a card per
  topic, tagged with its class as a verb (*Yours to set*, *Stricter only*, *Always true*, *Needs a
  restart*), rows of name and one line beside the control, a unit inside the number field, a
  *Default* / *Saved here* badge whose title gives the environment's value, and a sticky save bar
  shown only while something differs (Discard / Save). The precedence table stays, folded. Lowering
  history still opens `Destructive` before anything is saved; the corpus tiers are rows with the
  three drawn on one time axis, and their apply sits in a danger zone with its real preview.
  Guarantees are rows and pills, never inputs (draft §6.1), with each reason behind an info button;
  start-up values are named rows with their variable.
- **Consequences**: one new console module (`setrows.js`, served and pinned); no route or rule
  changed. The widths are set through the style property (CSSOM), which the CSP's `style-src
  'self'` allows.


## 527. The proxy is installed by hash, reached by address and explained in one line (unreleased)

- **Context**: a customer's proxy is the one piece of NetCoreNOC that runs on a network the NOC
  does not run. The review against a Zabbix-proxy-like deployment found five gaps: the installer
  trusted whatever it downloaded; `--server` took a name only (an appliance known by its IPv4 or
  IPv6 address was refused or misread); `urllib` silently followed `HTTPS_PROXY` from the
  environment, so `test` checked one path and the batches took another; a failure was a list of
  checks with no conclusion; and the container recipe did not run as written (BuildKit's
  `COPY --chmod` made `/opt/netcorenoc-proxy` 0644; a root-owned 0600 token could not be read by
  uid 10162; `-p 162:1162/udp` can rewrite every device to the bridge's gateway).
- **Decision**:
  - **Supply chain.** The broker's page shows each file's SHA-256 (`/proxy/SHA256SUMS`) and every
    command checks it before running anything: `sha256sum -c` for `install.sh`, `--sha256` for the
    zipapp, `Get-FileHash` on Windows, `--build-arg PROXY_SHA256` (and an optional base image
    digest) for the image. Downloads are https-only (`--proto '=https' --tlsv1.2`); plain http is
    accepted for loopback alone, matched exactly. Python runs isolated (`-I`) everywhere it starts
    the zipapp. `--ca-file` installs a private CA once and an upgrade reuses it.
  - **Addresses.** `server` may be a name, an IPv4 address or an IPv6 address, bare or as a URL;
    a bare address becomes `https://…` (IPv6 bracketed) and an unbracketed IPv6 URL, credentials,
    a query or port 0 are refused by name. `listen = [::]:1162` is dual-stack; an IPv4 device heard
    there is its IPv4 address (`plain_source`), so `allowed_sources` and the appliance see one device.
  - **Outbound proxy.** `http_proxy = http://host:port` is the only proxy the batches use: the
    opener never reads the environment, and `test` checks DNS and TCP against that proxy.
  - **Troubleshooting.** `test` ends with one `RESULT:` line (reached / warnings on / blocked at
    *step* — *fix*); a TLS name or address mismatch names the SAN entry needed (`IP:` or `DNS:`);
    in a container, `test` warns when every trap comes from the gateway (NAT). `report` prints one
    page for the NOC — version, settings, test, status, latest senders, log tail — with the token
    and anything token-shaped hidden.
  - **Container.** `--network host --read-only --cap-drop ALL --security-opt no-new-privileges`;
    the directory exists before `COPY --chmod`; the token is `chown 10162`.
  - **Installing from GitHub.** Not recommended: `refs/heads/main` moves under the customer (an
    install is not reproducible), the proxy can be newer than the appliance it talks to, and many
    customer networks reach the NOC but not GitHub. The appliance serves the build that matches it;
    the guide (§10) shows how to rebuild it from a tag and compare the hash.
- **Consequences**: one new module in the zipapp (`proxy/report.py`), one key (`http_proxy`), no
  third-party dependency. Tested on a lab network: install by IP literal with a private CA, five
  devices, WAN outage buffered and drained, refused vs dropped firewall, CONNECT proxy with the
  environment's ignored, Docker pinned build and NAT detection. IPv6 is covered by unit tests only
  (the lab kernel had no AF_INET6).

## 528. Found by people using it: the rate limit is each caller's; an unsaved section is not left unnoticed (unreleased)

- **Context**: four personas driven by AI agents in real browsers, on a lab network sending live
  traps, used the console at once (an operator working a case, a customer's admin, the appliance's
  admin, a scoped viewer). Three things a person meets were wrong:
  1. the API's rate limit was a bucket **per client address**: four people opening the Overview
     together from one address — a NOC behind one NAT, VPN or the reverse proxy that terminates
     TLS — were answered *429* and saw "Could not read planned work. rate limit exceeded";
  2. in Settings → System, changing a value and opening another section dropped the change
     without a word, and closing the tab did too;
  3. a resolved case told its own owner "Read-only for you." beside a composer they could use: the
     line said *no workflow button* as if it were *no permission*.
- **Decision**:
  1. the bucket is the caller's: `principal.ref` (`user:<id>` or `token:<id>`), the address only
     when there is none. Identity is resolved before the limit (unchanged), so an unauthenticated
     flood is refused at 401 and a busy caller is still limited — wherever it comes from;
  2. General and Data retention report whether they differ from what is saved; while one does, the
     section menu holds the click and says so (`LeaveGuard`: *Stay* / *Discard and open …*) — the
     console has no `confirm()` — and `beforeunload` asks before the tab closes;
  3. the line says why nothing is offered: *Closed: nothing more to do.*, *Resolved: nothing to act
     on unless it reopens.*, *Owned by …*, *Nothing to act on now.*, and *Read-only for you.* only to
     a reader without `cases.work`.
- **Consequences**: one test proves two callers at one address have two buckets and the busy one is
  still refused (it fails with the per-address key). No route, rule or schema changed. Also checked
  in the same run and found sound: cross-broker isolation in every screen and JSON response, a
  customer admin's URL probing (`#/brokers/1..5`, Settings), a case taken, updated, sent, resolved
  and closed by the appliance's own loop — frozen, with posts refused 409.

## 529. A recording runs on the stream's clock: a stalled process does not swap its probe (unreleased)

- **Context**: CI failed `test_a_recording_captures_the_full_feature_vector` once with
  `{0, 15} == {15}`: part of a recording carried no feature vector. The recorder's probe runs under
  `SafeScorer`, whose per-call budget (0.5 s) is **wall-clock** and degrades for good after one call
  over it. Late in the suite, under coverage, full garbage collections of the test session's heap
  measured 0.43–0.53 s; one landed inside a scoring call, the probe fell back to the formula
  mid-stream, and every later candidate was recorded without its vector — silently.
- **Decision**: the recorder (`eval/synth/record.py`) lifts the budget on each activation
  (`budget_s = inf`): a recording runs on the stream's clock, and a stall of its own process is not
  a slow scorer. Any other degradation — an exception, a non-finite logit — still happens, and the
  recording is then **refused** (`RecordingError`) instead of written with empty candidates.
- **Consequences**: two tests. One makes every scoring call read as a full second; it fails with
  `{0, 15}` without the change and passes with it. The other breaks the probe and expects the
  refusal. The appliance is unchanged: there one over-budget call still degrades to the formula,
  audited and warned. Not changed here, and worth deciding apart: a single GC pause in a large
  long-lived process can trip that one-strike budget.

## 530. The suite runs as the appliance's own role: a revoked privilege can no longer hide (unreleased)

- **Context**: after #524 every agent run failed with `InsufficientPrivilegeError`, *Assign a case
  to test* answered *Internal error*, and the NOC's loop logged `permission denied for table
  noc_case` on each tick. Migration 0052 froze a closed case with a `forbid_change()` trigger that
  has a condition (`WHEN (OLD.status = 'closed')`). `grant_runtime` takes **every** table with a
  `forbid_change()` trigger to be append-only and revokes `UPDATE` and `DELETE` from the runtime
  role on it (#453) — so `noc_case`, updated all day, became read-and-insert only for the appliance.
  The whole suite missed it: each test database was owned and used by one role, so nothing ever ran
  with what the runtime role is granted. Compose runs the appliance as `netcorenoc_app`, which owns
  nothing. A second finding of the same lab: one misplaced click stored a Google AI Studio key under
  xAI, and the appliance would have sent it to `api.x.ai` — the key's host is checked (#470), its
  shape was not.
- **Decision**:
  1. `append_only_tables` counts a `forbid_change()` trigger only when it guards **every** row
     (`pg_trigger.tgqual IS NULL`); a conditional one guards some rows and makes no table
     append-only. `grant_runtime` runs on every start with an owner DSN and after `db migrate`, so an
     installation heals on its next start;
  2. the test databases are made **as Compose makes them** (`tools/pgtemp.py`): one `NOLOGIN` role
     owns and migrates the schema and grants the other, and every test connects as the other.
     `pgtemp.owner_url` gives a test the owner's connection where it means to — a tamper behind the
     appliance's back, DDL, the import (`db-import` runs as the owner). An append-only table is
     tested against both walls (`tests/support/walls.py`): refused to the runtime role for want of
     the privilege, and to the owner by the trigger. `NETCORENOC_TEST_ROLES=single` restores one
     role for a server where roles cannot be created;
  3. a key whose prefix is plainly another cloud provider's (`sk-ant-`, `sk-proj-`, `xai-`, `AIza`,
     `AQ.`, …, the longest match winning) is refused for this one at 400, naming the provider it
     belongs to and never the key. A local provider (`own_host`) claims no shape.
- **Consequences**: a test runs the NOC's own statements as the runtime role on an open case and is
  refused on a closed one; it fails without the change. The tests that tampered through the
  runtime role now say whose access they use; no test was skipped or relaxed. A grant the
  appliance's role lacks now fails the suite, not production. Nothing in the schema changed.

## 531. Found in the deployed-shape QA: a failure said nothing, a wake crossed customers, a host became one element (unreleased)

- **Context**: a QA pass in the shape the appliance ships — Compose, two database roles, two
  customers' networks each behind its own broker, a viewer limited to one customer and an editor
  limited to the other, agents on Google AI Studio — driven in a real browser and against every
  `GET` of the API as each account. Isolation held on 28 screens and every read. Six defects did not:
  1. **A refusal rendered as nothing** (F159). 36 screens showed `error.detail || error.message`. A
     FastAPI validation failure's `detail` is a **list of objects**, and Preact drops an object
     child, so *Change password* with an empty field, among others, answered with an empty red
     line. F149's fix (`readableDetail`) had been applied to one screen;
  2. **Learning failed for someone limited to one broker**: one visible broker draws the
     one-network screen, which asked for the Default broker's models — a broker that person cannot
     read;
  3. **Waking an agent on a case crossed customers** (F160). `POST /api/noc/agents/{id}/invoke`
     took a `situation_id` and never checked it against the caller's customers, nor against the
     agent's (`assign` checks both, #515): an editor limited to Vivo woke an agent on a Claro case,
     and the agent read it;
  4. **An agent's webhook could name a metadata service**: `169.254.169.254` or `[fe80::1]` was
     accepted, a server-side request to the cloud's credentials endpoint;
  5. **A host's devices became one element** (F161). Docker's port proxy gives every UDP datagram
     sent from the machine it runs on the bridge's gateway as its source, so 40 simulated routers
     were one element, `172.18.0.1`, and correlation had nothing to tell apart — silently;
  6. ***Assign a case* said there was nothing to assign** while three cases were open, pending a
     carrier: it read the queue and the worked cases, and the server hands a pending one over too.
- **Decision**:
  1. one function words a failure, `api.js::failureText(error, fallback)`, and no screen reads
     `.detail` itself; a test fails on a module that does;
  2. the one-network screen asks for the broker the person sees (`modelsBroker()`);
  3. `invoke` checks the case against the caller's scope — **400 `no such case`**, the same answer
     as for a case that does not exist — and refuses an agent that does not serve the case's
     customer at **409**, as `assign` does. A test walks **every route** whose body carries a case
     (`situation_id`, `from_situation_id`, `to_situation_id`) and fails on one whose handler calls
     none of the scope checks; `/api/noc/exec` is exempt, its lease bounding it;
  4. a webhook is never a link-local address, as it is never multicast;
  5. a broker that receives on its own port and has an element at the container's gateway says so,
     to whoever reads every broker: *Traps arrive from `172.18.0.1`, this container's gateway …
     Send them from another machine, or through a proxy* (`source_rewritten`). Nothing is merged
     or rewritten back — the appliance cannot know the true source;
  6. *Assign a case* lists every live case (`view=live`).
- **Consequences**: each defect has a test that fails without its change. Not changed, and offered
  to the owner: `/openapi.json` is public (F41, deliberate); the `server: uvicorn` header; an editor
  limited to some customers may pause or wake an agent that serves every customer (#515 allows it);
  a body is validated before the caller's role is (422 before 403); and the API's shape — 229
  operations, no version prefix, two styles of delete (`DELETE` and `POST …/delete`), 139 of 140
  mutations documenting only 200 and 422, and the scope checks repeated in 15 modules, which is how
  `invoke` came to lack one. A single scope dependency is the remedy for the last.

## 532. PostgreSQL 18 and Python 3.14; the database image without `gosu`; a critical finding fails CI (unreleased)

- **Context**: the owner's scanner rated the database image critical, **10/10**. Scanned with Trivy
  (December 2026): `postgres:17.5-alpine` — 6 critical, 105 high; one critical is CVE-2025-68121
  (CVSS 10.0) in the Go standard library `gosu` was built with, three more in the same binary, two
  in OpenSSL (CVE-2026-31789). `python:3.12.8-slim` (Debian 12.9), the appliance's base — 9
  critical, 129 high (OpenSSL, GnuTLS, Perl, zlib, SQLite). The official 18.7 and 19.0 images still
  ship `gosu` with the same finding: a newer tag alone does not clear it. The dependency floors in
  `pyproject.toml` were two years old (`fastapi>=0.115`, `cryptography>=43`), the CI ran Python 3.12
  only, and Dependabot watched no base image.
- **Decision**:
  1. **PostgreSQL 18.7** (Alpine 3.24), built from `deploy/postgres/Dockerfile`: the official
     image, `apk upgrade`d, **`gosu` removed**, `USER postgres`. Its entrypoint calls `gosu` only
     when it starts as root, so it never needs it, and the container drops the five capabilities it
     needed (`CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `SETGID`, `SETUID`) — none is added back. 18, not
     19.0: a first major release is not what an appliance's database starts on; 18 is supported to
     November 2030. The volume is mounted at `/var/lib/postgresql` (18's layout, room for
     `pg_upgrade --link` later) under its old name, so an unmigrated cluster stops the start with the
     image's own message instead of an empty database being created beside it;
  2. **Python 3.14.10** on Debian 13 (`python:3.14.10-slim-trixie`) for the appliance, the lab's
     devices and the proxy's image; `apt-get upgrade` at build; and **no `pip` in the running image**
     — nothing runs it, and its vendored urllib3, msgpack and `pkg_resources` were findings. 3.14,
     not 3.15.2: wheels for every dependency, and a year of fixes behind it. `requires-python` stays
     `>=3.12` (Ubuntu 24.04 LTS); CI's suite runs on **3.12 and 3.14**;
  3. each dependency's floor is the release this version is tested with (December 2026);
  4. the `compose` CI job scans both built images (Trivy 0.77, pinned) and **fails on a critical
     finding that has a fix**: one with no fix fails nothing, since no rebuild clears it;
     Dependabot now watches the Dockerfiles and compose files.
- **Consequences**: measured, with the same scanner — database image **0 critical** (14 high, every
  one an Alpine package `apk upgrade` fixes; this sandbox's network blocks the Alpine mirror, so the
  measurement is without it), appliance image **0 critical** (54 high, 47 without a fix in Debian
  yet). The suite passes on Python 3.12/PostgreSQL 16; on 3.14/18 it passes but for the tests that
  need `git` or `pg_dump` and the three answers that say "in a container", none of which the
  container it ran in could give. `make eval` prints the same digest on both (`c80b818b…`). A 17-to-18 dump and restore of the QA lab kept every row and the audit chain
  (`audit verify` OK, the chain's digest unchanged), and an agent ran on Gemini afterwards. With
  Compose the upgrade is a dump and a restore (MIGRATION.md); elsewhere nothing changes. The Nix
  flake still pins nixpkgs 24.11 and Python 3.12: updating its lock needs a network this change
  was not made on.

## 533. The owner's second round: agents woken at their tier, routines as tools in a tree, a person's profile (unreleased)

- **Context**: the owner, after #531 and #532, on a lab like theirs:
  1. **AI agents were no longer woken for queued cases.** Two causes, both silent. A **critical**
     case starts at Tier 2 (#523); with no Tier 2 for its customer, `pick_entry` found nobody and
     the case waited in the queue while an entry agent sat idle at Tier 1 — and a case Tier 1
     held that *turned* critical climbed straight to the people, whose cases are never routed to
     an agent again. Then, with the lab's relay to the provider down, every run ended `failed`
     on *Connection refused*: #520 resumed a run only on a busy status (429, 5xx), so a provider
     that could not be reached at all left the case with an agent that never ran;
  2. **Routines were too narrow.** Every step needed a vault credential, even to ping; a routine
     read one device, the case's; a routine could not reuse another; and nothing told an agent
     what a routine takes and what it answers. The owner's example could not be written: on a
     Ciena Waveserver, `xcvrs show xcvr 32` — and *AdminState UP and LinkStatus DOWN* means *link
     Circuito ID FBDK/249935/002/ZFS down — contactar Zayo via email (ler work contact Zayo)* —
     was refused as a write: the checker read the first word as the verb;
  3. **A person's photo was missing from their posts** on a case's feed (the Broker's verdicts
     showed it): the feed resolved names but never photos. And there was no way to see who
     someone is — nothing opened from a photo or a name.
- **Decision**:
  1. **Tier 2 leads a critical case when there is a Tier 2; otherwise Tier 1 works it.**
     `pick_entry` falls back to the entry agent when nobody works at or above the priority's
     start; the loop climbs a case that turned critical only when `next_up` finds someone above,
     reading the case's customer (`noc_cases_routed` carries it) so a Tier 2 hired for another
     customer is nobody. **A provider not reachable** — refused, reset, timed out, no route; an
     SDK's `APIConnectionError` or `APITimeoutError` — is **transient** like a busy one: the run
     resumes after 60 s, up to #520's three resumes. A quota spent for the day still is not;
  2. **A routine is a tool, and routines form a tree** (DSL unchanged for what was stored):
     - **inputs** (`host`, `text`, `number`, each with a description): a routine runs with them
       alone, with no case — `POST /api/noc/playbooks/{id}/run` with `inputs`, the console's *Run
       now*, `noc_run_playbook`. Without a `match` it is a tool and never runs on its own. A run
       with no case uses only the routine's customer's credentials, or those of no customer;
       a case's run, only the case's customer's (fixed: it used to accept any customer's);
     - **its contract** — inputs, and every result its `report` ends may answer with their
       summaries — is computed from the document (`contract()`), served with the routine and shown
       on its page: how to call it, as an MCP tool's schema;
     - **steps with no credential**: `reach`, `ping` and `trace`, run by the appliance itself
       through the kernel's unprivileged ICMP socket (`SOCK_DGRAM`/`IPPROTO_ICMP`, errors read from
       `IP_RECVERR`), never a `ping` or `mtr` binary and never a capability; a trace reports per hop
       as mtr does and names where the path degrades. Bounded: 10 echoes, 30 hops of 5 probes,
       4 probes at once; the unspecified, multicast and broadcast addresses refused;
     - **any device**: each step may name its `host` (a template over the inputs and saved values),
       so one routine reads both ends of a circuit and compares them; **`save`** captures a value
       from an answer (a regex); **value tests** (`is`, `is_not`, `is_one_of`, `number_above`,
       `number_below`, `any`) branch on it; texts may cite it, and one the run never read shows
       *(not read)* — in what the NOC reads only, never in what is sent to a customer;
     - **`routine` steps** call another routine with inputs; its `result` is the step's answer.
       At most **three deep**, never a routine already on the way; every routine called must be
       one its author may read, at or below its tier, checked at write and at run;
     - **a `report` end** answers `result` (a short code) and a summary; nothing is applied;
     - **an agent writes one from a guide**: `GET …/playbooks/guide` (`noc_routine_guide`) gives
       every action, test, capture and end, with four worked examples that validate — the owner's
       Zayo XCVR, a ping that decides whether to read the port, two ends compared, a routine
       reused — and `POST …/playbooks/check` (`noc_check_playbook`) validates a draft as a write
       would, storing nothing, and returns its contract and what it calls;
     - **object-first CLIs**: `show` as the second word is read-only for a fixed set of objects
       (`xcvr(s)`, `port(s)`, `alarm(s)`, `chassis`, `interface(s)`, `lldp`, `log(s)`,
       `module(s)`, `ntp`, `pm`, `ptp(s)`, `slot(s)`, `software`, `system`); a write word anywhere
       in the command still refuses it;
     - **runs asked for on demand** are bounded: 120 s each, 8 at once, one per routine and caller;
     - **a trace into silence gives up**: after five hops in a row that answer nothing
       (`SILENT_HOPS`) — a firewall that drops ICMP no longer holds the run for the rest of its
       30 hops; the report's last hop is the last one that answered, never `???`;
     - **the contract names each result once**, with every summary its ends give;
     - **a check warns, never refuses, what is valid but almost surely not meant**
       (`routine_guide.lint`, `warnings` in the check's answer and under the form): a value test on
       `detail` of an `ssh` or `snmp_get` step — the step's one-line status, not the device's answer.
       Seen live: the agent's first Zayo routine tested `read.detail` for *LinkStatus : DOWN*, a
       branch that could never be taken; the warning names the test to write instead
       (`{"contains": "LinkStatus : DOWN"}`); the guide says so in its rules, and a write's answer
       carries the same warnings — the agent that met a refusal at the check stored without
       checking again;
     - **a replace keeps what it is not given** (F170): `customer_id` and `tier` left out of
       `noc_update_playbook` are the routine's own; `"customer_id": null`, said, makes it every
       customer's. Seen live: an agent replaced a Vivo routine's tree alone and made it every
       customer's. A check refused for a callee of one customer says to give `customer_id`;
  3. **A person's profile.** The feed resolves each author's photo with their name;
     `GET /api/people/{uid}` serves a profile — photo, name, username, role, since when, disabled,
     and a **Brief Summary** — read-only, under the photo's rule (#402): your own always, someone
     else's only for a role that sees people; a viewer's refusal is the same 404 as no such person;
     never an address. The summary is at most 600 characters, lines of printable text (a tab reads
     as a space; no other control character, no bidi override; at most one blank line in a row),
     **sealed** like the name (#453) and audited as `summary_set` — never its text. A photo or a
     name on a case's feed and holder, the NOC overview and a situation's history opens it
     (`#/people/<id>`).
  4. **An agent's empty answer is never a success.** Seen live with an OpenAI-compatible provider:
     after its tool calls, the model answered nothing — no call, no text — and the run ended
     `succeeded` with nothing done. Both runners now ask once more (`EMPTY_TURN`: continue the work
     with the tools, or say why it stops), recorded on the run as *an empty answer; nudged*; a second
     empty answer ends the run `failed`. **A mention's run is told what the post asks** (F171): its
     first message quotes the newest post by a person that names the agent as the run's task —
     seen live, an agent told only to read the feed worked the case instead and said it had done
     what was asked.
- **Consequences**: a test fails without each change — the tiers (`test_noc_tiers`), the resume
  (`test_noc_resume`), the empty answer (`test_noc_providers`), the mention's task
  (`test_noc_mentions`), the DSL and its probes on a fake socket (`test_noc_routine_dsl`), the API
  (`test_noc_routine_tools`) and the profile (`test_profile`); each defect is a finding, F162–F171.
  Two migrations, both additive: `0053` (a run's case may be `NULL`), `0054` (`app_user.summary`).
  The `/api` surface is 230 operations (+3: the guide, the check — both before
  `…/playbooks/{playbook_id}`, which would read them as an id — and a person's profile); three
  console modules are new (`admin/profile.js`, `parts/routinerun.js`, `parts/routinedoc.js`, the
  form's catalogue, split so that neither file exceeds its size guard). Outside Compose, `ping` and
  `trace` need `net.ipv4.ping_group_range` to include the appliance's group (MIGRATION.md); with it
  unset they answer *ICMP is not permitted here*, and the other steps are unaffected. Not done, and
  offered: a routine's steps run one after another, never in parallel; a profile is not scoped by
  customer — an editor limited to one customer sees another's people as they already see their names
  and photos (#402). Dependabot's pull requests 75 and 76 moved the test database to PostgreSQL 19.0
  and the lab to Python 3.15.2 alone — the product's Dockerfiles name their base through an ARG,
  which it does not read — against #532's choice and the parity those files state: they are closed,
  and Dependabot now proposes patches only for `postgres` and `python`; a new major or minor is a
  decision for the whole appliance, with its migration. Pull request 72 (`action-gh-release` 3.0.5,
  pinned by SHA) is taken here.

## 534. A review round: CI's time, a Gemini agent that could not write a routine, the database and the routes (unreleased)

- **Context**: the owner asked for a round without new features: bugs and slow code, the folders
  against the code, the CI's two hours, the database's comments and practice, leaks in the API's
  routes, obsolete documents — and the whole signal flow again in a real browser, the Gemini agent
  included, with the same AI Studio key. Then, without implementing it, what a 99 % yearly SLA
  (at most 87.6 hours down) would take with an active-passive pair and automatic failover.
- **Decision**:
  1. **CI** (F174): the suite runs once per job, on every CPU — `pytest-xdist` is a dev dependency,
     `make test` and `make coverage` run `-n auto --dist loadgroup` (`PYTEST_WORKERS=0` for one
     process); the evaluation tests share one replay of the corpus per mode, on one worker; the
     harness runs once and is hashed; `pipefail` where a step pipes into `tee`; `push` on `main`,
     pull requests, `workflow_dispatch`, and a pull request's newer commit cancels its older run.
     Nothing is skipped and no test is removed. On `main`'s last run the serial suite took 29
     minutes on 3.12 and 17 on 3.14, each run twice; locally, on four workers sharing the CPU with
     the lab, 3 999 tests ran in 20 minutes with coverage at 90.17 %;
  2. **Free-form objects are asked of an OpenAI-compatible model as JSON text** (F172), in the
     `openai` adapter only; an empty answer says the provider's finish reason;
  3. **Underscore emphasis only outside a word** in an agent's Markdown (F173);
  4. **A test that drives the engine waits for its last batch to commit** (F175): the suite's first
     parallel run read a history without it, because the helper slept 50 ms after the last event
     was counted, and an event is counted before its batch commits;
     and the storm check counts the kernel's drops on its own socket (F176), not the host's, which
     a neighbouring worker's socket had added to;
  5. **Documents**: four closed roadmap items removed (two-factor, shipped in #482; d3, gone in
     #383, twice; DOM tests in CI, since #335); two plans no longer say they live on a branch;
     MIGRATION.md names `tests/ui/test_build_step.py`; the CI step that named d3 names the vendor
     checksums;
  6. **High availability is a plan, not code** ([`../plans/high-availability.md`](../plans/high-availability.md)):
     99 % needs no second node — a watched appliance whose restore is rehearsed under four hours
     keeps inside 87.6 hours — and an active-passive pair makes it robust. The appliance already
     elects its one writer through PostgreSQL (the instance lock) and stops when it loses it; what
     a pair needs is a standby that waits for that lock instead of refusing, a watchdog, one
     address, the spool carried across, the same two keys, and a read-only Settings page. The
     owner decides before anything is built.
- **Found, and left as it is**:
  - **The database**: every table has a primary key; time is `timestamptz`; identities, `CHECK`s,
    `COLLATE "C"` where order matters, `forbid_change` on the append-only tables, `REVOKE` from
    `PUBLIC`, the one `SECURITY DEFINER` function with its `search_path` pinned. The migrations are
    well commented; the catalog is not (`COMMENT ON` for none of the 86 tables) — offered as one
    additive migration. Twenty foreign keys have no index of their own; none is on a path that
    deletes its parent (a case is never pruned, #459) or reads by it, so none is added;
  - **The routes**: the 230 operations were driven as each role and as another customer's editor —
    no secret in an answer, no row of another customer's, a 500 that says nothing. Still offered
    (F41): `/openapi.json` is public while `/api/reference` asks for `tokens.manage`, and the
    `server: uvicorn` header; the scope check is written out in fifteen route modules where one
    dependency would do;
  - **The folders**: `api/` holds the agents' runtime (`agent_*.py`), the request models, the views
    and the gates side by side — candidates for `api/agents/`, `api/models/`, `api/views/` and
    `api/security/`, which the two-level guard allows; `store/` is 72 modules flat. A move is a
    pull request of its own, with the src pin and the route baseline, never mixed with a fix;
  - **The console**: 174 ES modules and 32 stylesheets, no build step (a test, not an intention),
    revalidated by ETag and served uncompressed — a gzip layer and `modulepreload` are the cheap
    halves of the first load;
  - **The live flow**: an email from a customer that matches no case is kept for the Email tab and
    notifies nobody (a notification kind is a migration, `0051`'s `CHECK`); the mailbox wizard's
    own test message is read back as two refused emails; an agent's run reads 130–165 k input
    tokens.
- **Consequences**: a test fails without each change — the adapter
  (`test_noc_providers.py::test_a_free_form_object_is_asked_for_as_json_text_and_read_back`), the
  Markdown (`test_noc_ux_dom.py::test_an_agents_name_with_underscores_is_not_read_as_emphasis`),
  the helper (`test_main.py::test_driving_the_engine_returns_once_its_last_batch_has_committed`);
  the storm check (`test_storm_check.py::test_the_kernel_drops_counted_are_the_storms_socket_alone`);
  the CI's are its own jobs. No migration, no route, no new module; `markdown.js`'s pin moves.

## 535. The schema asks for an identity, the server names nothing, and the catalog describes itself (unreleased)

- **Context**: two items ADR #534 offered, which the owner chose for this round. `/openapi.json`
  served the whole API's map to a caller the appliance does not know (the ROADMAP's F41 item),
  while `/api/reference` asked for `tokens.manage`; every answer carried `server: uvicorn`. And the
  catalog carried no `COMMENT ON` for its 86 tables. The owner asked that nobody who used the
  schema lose it: a script or generator that downloaded it, the console's link on Service tokens,
  and the agents.
- **Decision**:
  1. **The schema is served at `GET /api/openapi.json`** to any signed-in person or token
     (`self.read`, `unscoped`: the routes' shapes are the same for every caller and name no
     element). The appliance knows every caller of the map it serves; it gains nothing by hiding
     it from a viewer, whose console already calls those routes. Following the FastAPI and OWASP
     guidance, the protection is not the hiding: every route still enforces its own capability.
  2. **Nobody loses it**: `/openapi.json` answers **308** to the new address and serves nothing
     else, so a script that sends its token keeps its URL (a client keeps `Authorization` on a
     same-origin redirect); the console's link opens the new address with the session;
     **`netcorenoc openapi [--output FILE]`** writes the same document with no database, no network
     and no token (`api.app.openapi_document` builds the application from its routes alone), for a
     generator in a customer's build; agents and the MCP endpoint read `app.openapi()` in the
     process and never went through HTTP. The redirect is registered first, as a Starlette `Route`
     with GET and HEAD — where and how FastAPI registered its own — so the route order and the
     route shapes the declaration gate knows do not move; `add_route` is confined to it by a test.
  3. **No `server` header**: uvicorn's `server_header=False`. It told a caller nothing it needs and a
     scanner what to try; `date` stays.
  4. **The catalog describes itself** (migration `0055`): a one-line `COMMENT ON` for every table
     and every function — what a row is and, where it holds, the rule a reader must not miss
     (append-only, one row, sealed at rest). No comment names a secret or a key: every role that
     connects can read them. A test refuses a table or a function without one, or with one longer
     than 120 characters or on several lines; the reasons stay in the migrations.
- **Examined, and left as it is** — the database, read on the lab's data: no duplicate or
  prefix-redundant index; the two tables rewritten most (`varbind_profile`, `meta`) are updated
  100 % in place (HOT), on the fillfactors already set; types are `timestamptz`, identities,
  `jsonb`, no `serial`; of the twenty foreign keys without an index of their own, the only parent
  ever deleted is a vault credential, whose children are one mailbox row per customer, and the
  joins that use the others start from one-row tables. Seventy-eight indexes are unused in the
  lab, which proves nothing about a production year: dropping one needs `pg_stat_user_indexes`
  from a real deployment.
- **Consequences**: `tests/api/test_schema_access.py` (anonymous, each role, a token through the
  redirect, the offline document equal to the served one, the agents' tools, and over a real socket
  no `server` header) and `tests/store/test_catalog_comments.py`, each failing without its change.
  One route and one migration; the served surface, the route baseline, the unscoped count and the
  src and console pins move by those.

## 536. `api/` is split into its domains, and `tests/api/` mirrors them (unreleased)

- **Context**: the owner deferred this split from the round of ADR #535 and asked for it now.
  `api/` held 51 modules at its root and 57 route modules in `api/routes/`. DECISIONS #278 kept one
  flat `routes/` because, at 15 route modules, no route module imported another and a functional
  grouping averaged 2.4 files. At 108 modules both premises had gone: two route modules import
  another (`brokers/broker_snmp` → `settings/snmp`, `cases/case_feed` → `cases/case_email`), and
  the helpers each route group imports already formed clusters in the import graph.
- **Decision**:
  1. **One package per domain, derived from the import graph and each route's URL prefix**: `core/`
     (the machinery every route module imports), `models/` (the request models, `models_x.py`
     becoming `models/x.py`), and eleven domains: `web`, `access`, `settings`, `situations`,
     `learning`, `network`, `brokers`, `noc`, `cases`, `customers`, `agents`. A view or gate lives
     in the domain that uses it; `core/` holds what several domains share. This is package by
     feature, the layout FastAPI's larger code bases converge on, and it spends the second nesting
     level the way `engine/` already does (DECISIONS #210): `api/<domain>/<module>.py`.
  2. **A move, not a rewrite.** Module names are kept except where two would collide in one
     package (`routes/mcp.py` → `agents/mcp_endpoint.py`, beside `agents/mcp.py`). `app.py`
     registers each route module in the same order, as `<domain>.<module>.register(app, ctx)`, so
     the route baseline is unchanged; each domain's `__init__.py` imports its route modules for it,
     as `routes/__init__.py` did.
  3. **`core/` and `models/` import no domain**, which
     `tests/repo/test_layers.py::test_the_api_core_imports_no_domain` asserts from the AST. The
     domains may import each other where the graph says they do (`cases` → `noc` for its gate,
     `agents` → `cases` to close a case).
  4. **`tests/api/` gets the same folders.** Five test modules imported a helper from another test
     module, which only worked while they shared a folder: three moved beside what they import
     (`test_active` beside `test_activity`, `test_noc_automation` beside the routine tests, the
     customer-access tests together under `access/`), and the scope helper two folders use moved to
     `tests/support/scopeutil.py`, since a test module is not a helper library.
- **Consequences**: no behaviour change. The OpenAPI document grows by the few characters handler
  docstrings gained naming their new paths, which moves the behaviour record's schema lines and
  nothing else; the src pin moves with the tree.

## 537. An agent's run spends its tokens on the case, not on its prompt (unreleased)

- **Context**: the owner asked for fewer tokens per agent run (130 000 to 165 000 at the time),
  the provider's cache used well and the spend managed, after Paperclip and the practice of the
  day. Measured on the lab's Gemini agent (Gemini 3.5 Flash-Lite through AI Studio's
  OpenAI-compatible API): before the conversation, every turn sent **10 593 tokens** — the NOC's
  rules (~2 000) and fifty tool definitions (34 107 characters, ~8 500) — and a run took 8 to 14
  turns, so it read 60 000 to 340 000 tokens, three in four of them that prefix again. Each run
  opened with `noc_me`, then the case, its alarms and its feed, one turn each. Gemini's implicit
  cache served the prefix, unreliably (one of three identical calls in a probe), and the `openai`
  adapter counted every cached token as a fresh one.
- **Decision** (`api/agents/agent_context.py`, for both in-process adapters):
  1. **Lean definitions** (`mcp_tools`): no `title` FastAPI derives from a field's name, no null
     `default`, an optional nullable field as its type alone, and each tool described by its
     docstring's first paragraph — the rest of a docstring is for the API's readers. MCP clients
     get the same listing; the tools, names and arguments are unchanged.
  2. **A toolset, not every tool** — tool search, after Anthropic's tool search tool and OpenAI's
     deferred tools, done in the loop so it works on any Chat Completions provider: four groups
     most runs never use (`DEFERRED`: routines, the organization, the NOC at large, maintenance
     windows) are loaded with `noc_load_tools`, and shown after the core so no definition sent
     before moves: a load changes the tool list once, so the cache misses once after it and then
     holds, rather than at every turn. A deferred tool called by name runs — its key may
     call it — and its group is shown from then on. An advisor starts with the organization. The
     system prompt names the groups: seen live, a model shown only the loader did not load the
     group a person asked it to use (run 35), and did with the line (runs 38, 39).
  3. **Fewer turns**: who the agent is opens its prompt (`GUIDE_START` replaces "call `noc_me`
     first" for an agent the appliance runs), and the rules ask for the case, its alarms and its
     feed in one turn. The prompt changes only with the agent, so it is cacheable across runs.
  4. **Old answers cleared** (observation masking): the newest five tool results stay whole;
     older ones are replaced by a line naming the tool once together they reach 12 000
     characters — one cut, so the cache misses once and not every turn. Masking matched LLM
     summarization at half the cost in "The Complexity Trap" (2025), and the last five tool calls
     were the best window in "Less Context, Better Agents" (2026).
  5. **A budget per run**, after Paperclip's hard stops: `max_run_tokens` (default 300 000, 20 000
     to 5 000 000), the model told to finish at 80 % and the run ended, failed and not resumed, at
     the limit. 200 000 was tried first and stopped a routine run live right after its last post.
  6. **What the cache served is recorded** (`noc_agent_run.cached_tokens`, migration `0056`): the
     OpenAI-compatible `usage.prompt_tokens_details.cached_tokens` (OpenAI, Gemini, xAI) and
     Anthropic's cache reads, shown on the run. An OpenAI-compatible agent's admin may set a cached
     price; unset, a cached token costs what any input token does — a budget never stops later.
  7. **A resumed run is told the mention it was woken for** while the agent has not answered it on
     the feed — found live: a mention's run cut short by a busy provider (HTTP 503) was resumed
     without the post, and did the case's routine work instead (run 37).
- **Measured after** (same lab, same model): the prefix is **7 033 tokens** (−34 %); a short
  request ("the alarms, in three lines, change nothing") took **55 530** tokens and 5 tools,
  against 64 018 and 7 before, the three reads in one turn and no `noc_me`; **50 % to 68 %** of
  every run's input came from Gemini's cache. A routine written, checked, stored and run took
  132 786 + 204 659 tokens across two runs split by a 503, against 170 320 in one before, and
  then, on the final image, **119 055** in one run (61 % from the cache, the routines group
  loaded in its first turn, older answers cleared once). The spread is the model's own: it
  checked the routine six times in the first try and twice in the last, each check with the
  whole document, and nothing here shortens that. A case assigned to the agent took 56 075
  tokens (54 % cached).
- **Not done**: Gemini's explicit cache (`cachedContents`), a stored, billed-by-the-hour resource
  per agent, while the implicit one serves half to two thirds; summarizing the history, which
  masking makes unnecessary at these lengths; and running the opening reads for the model as
  synthetic tool calls, since Gemini 3 refuses a function call in the current turn without its
  thought signature, and putting them in the first message would raise a device's and a
  customer's text to the user's role (G6).
- **Consequences**: `tests/api/agents/test_agent_context.py` (definitions, toolset, masking,
  pricing, the budget, and two scripted runs), the resumed mention in
  `tests/api/cases/test_noc_mentions.py`, and the Claude adapter's cache reads in
  `tests/api/agents/test_noc_agent_loop.py`. One migration; the agent's Run settings gain "Most
  tokens per run" and a cached price; the src and console pins move.

## 538. The console's JavaScript and CSS travel gzipped, its modules are preloaded, and no API answer is compressed (unreleased)

- **Context**: the owner deferred gzip and `modulepreload` from #537's round to this one: compress
  the static JavaScript and CSS only, never the API's JSON. The console is 176 ES modules and 32
  stylesheets with no build step (principle 6), every one `no-cache` with a content ETag (v0.23.0).
  Measured in Chromium against the compose lab: a load is 224 requests and **2 040 KiB**; every
  module is imported statically from `app.js`, **seven levels deep**, so the browser learns the
  graph one level per round trip; and over 40 ms and 20 Mbit/s a cold load took **~1 940 ms** and a
  reload — 209 revalidations, each a 304 — ~1 700 ms.
- **Decision**:
  1. **gzip for `application/javascript` and `text/css` only** (`api/web/compress.py`), chosen in
     the static route by the request's `Accept-Encoding` (weights read as RFC 9110 §12.5.3 says;
     `gzip;q=0` refuses). Each file is compressed once per process at level 9 with `mtime=0` and
     kept in memory (~660 KiB) — a precompressed sibling's cost without a build step or a second
     file on disk; what the browser decodes is the file, byte for byte.
  2. **One validator per representation**: the gzip body's ETag is the file's with `-gzip`, and
     both carry `Vary: Accept-Encoding`, so a 304 is only ever for the bytes the browser holds and
     a cache in between keeps the two apart.
  3. **Nothing else is compressed.** `index.html`, the SVGs and the WOFF2 font (compressed already)
     go as they are; there is **no compression middleware**, so no `/api` answer, signed in or
     not, is ever compressed: a secret beside a person's text in one compressed body is what BREACH
     reads back from its size. `docs/security.md` asks the same of a reverse proxy in front.
  4. **`<link rel="modulepreload">` for the whole graph** in `index.html`, breadth first after the
     stylesheets: all 175 modules are asked for while the head is read, not one level at a time.
     A hand-written list goes stale, so `tests/ui/test_modulepreload.py` reads the graph from the
     sources and holds the list to it exactly and in order, and fails if a module ever imports
     with `import()`, which the walk could not see. No `Link` header: 175 entries would pass the
     8 KiB header limit of common proxies.
- **Measured after** (same lab, same link, mean of three):

  | | before | after |
  |---|---|---|
  | Bytes per cold load | 2 040 KiB | **870 KiB** (−57 %) |
  | Cold load, HTTP/1.1, local | ~580 ms | ~375 ms |
  | Cold load, HTTP/1.1, 40 ms | ~1 940 ms | ~1 745 ms (gzip alone ~1 765) |
  | Reload, HTTP/1.1, 40 ms | ~1 700 ms | ~1 665 ms |
  | Cold load, HTTP/2 proxy, 40 ms, without / with the preload list | ~805 ms | **~575 ms** (−29 %) |

  Over HTTP/1.1 (uvicorn, built-in TLS included) the six connections a browser opens per origin
  bound the gain: 224 requests take ~37 rounds whatever their order, so gzip gives most of it and
  the preload list little. Behind a proxy that speaks HTTP/2 the requests share one connection and
  the list removes the seven-level waterfall.
- **Not done**: Brotli, which would need a runtime dependency; zstd, in the standard library only
  from Python 3.14 (the image's, not the oldest supported) and not decoded by every browser; and
  versioned, `immutable` module URLs, which would end the 209 revalidations of a reload but need
  `index.html` rewritten per release — a transformation principle 6 rules out, and the owner's to
  weigh.
- **Consequences**: `tests/api/web/test_static_compression.py` (gzip for JS and CSS, identity on
  refusal, validators, `Vary`, nothing else compressed, no API answer compressed, the header's
  weights, stable bytes) and `tests/ui/test_modulepreload.py`; `index.html` grows from 3 414 to
  14 909 bytes; the src and console pins move.

## 539. A routine's draft is kept on the server: a check sends what changes, a write names the draft (unreleased)

- **Context**: the owner's request for this round: make `noc_check_playbook` validate a draft
  already stored instead of receiving the whole document at every check — today the largest cost
  of the routine scenario. In the lab (#537) an agent writing the `ask10` routine sent the whole
  tree to every check and once more to store it: **12 whole-tree sends** in runs 38 and 39 (11
  checks), 3 in run 41. Each send is output the model writes — the slowest and dearest tokens —
  and, because a tool call stays in the conversation, input that every later turn reads again;
  #537's clearing of old tool *answers* cannot reach a tool call's *arguments*. A change to an
  existing routine was the same: read the tree, send it back whole.
- **Decision**:
  1. **The check keeps what it checked** (`noc_playbook_draft`, migration `0057`) and answers its
     `draft_id`, valid or not — an invalid draft is kept so the next check can fix it.
  2. **A fix is a JSON merge patch** (RFC 7396) on the draft: `{"draft_id", "patch"}`. A routine's
     steps are an object keyed by name, so one step's command, one branch list or one step removed
     (`null`) is a few dozen bytes; an array is replaced whole, which is how a step's `next` is
     meant to be read. Chosen over JSON Patch (RFC 6902): no paths or array indexes for a model to
     get wrong, and the patch has the routine's own shape. `engine/noc/routine_draft.py` merges it
     (the RFC's Appendix A is the test), refuses a patch nested deeper than 32 and a draft that is
     not one object of at most the routine's 64 KiB (400, nothing kept).
  3. **A write names the draft**: `noc_create_playbook` and `noc_update_playbook` take `draft_id`
     in place of `document` (exactly one of the two), validate it as a tree sent whole is, and
     drop it in the write's own transaction. The tool count does not change.
  4. **A change starts from the routine**: `{"playbook_id", "patch"}` takes the routine's tree,
     customer and tier as it stands. The draft records the version it was taken from, and **an
     update from it refuses a routine that changed under it** (409, *check again from the routine
     as it is now*) — a write never silently undoes somebody else's (the lost update conditional
     requests exist for, RFC 9110 §13).
  5. **A draft is its author's alone** (`user:<id>` or `token:<id>`): another caller's, or one
     past its day, answers as one that does not exist (404); a draft of a routine is read under
     that routine's tier and customer gates every time it is used. It is scratch, not a record:
     at most 20 an author, gone after a day untouched, pruned when a draft is written. The check's
     tool loses `readOnlyHint` and `idempotentHint`, since it now writes the caller's own scratch.
  6. **The console** keeps one draft per open form (its next check replaces it, a 404 after a day
     starts afresh) and still saves the tree it holds.
  7. **A free-form object stays text for Gemini when it is optional** (`agent_openai._free`):
     FastAPI 0.165 writes `dict[str, Any] | None` as `anyOf [object, null]` with no `default`, so
     once `document` became optional the adapter stopped asking for it as JSON text (#534) and the
     lab's first two runs ended in `MALFORMED_FUNCTION` right after the guide. The check sees
     through the nullable wrapper; `document` and `patch` are both asked for as text.
- **Measured** in the compose lab with the same agent (Gemini, Tier 1), asked in a case's feed in
  Chromium — one run each, so a direction rather than a mean:

  | | before (#537) | after |
  |---|---|---|
  | Whole-tree sends to write the `ask10` routine | run 41: **3**; runs 38–39: **12** | run 47: **1** |
  | The write's arguments | the tree (~1.4 KB) | `draft_id` and a note (~150 chars) |
  | Run 41 → run 47: tokens in / out, tool calls | 119 055 / 2 715, 11 | 95 165 / 1 415, 10 |
  | A change to a routine (one summary) | the whole tree, read and sent back | run 48: **0** — a 90-character `patch`, then `draft_id` (469 tokens out) |

  A harder routine (run 49, `save` and a trace) was again one send and a write by `draft_id`;
  every check in these runs was valid at the first try, so the fix-by-patch path is held by the
  tests, not yet seen live. The console's *Check* keeps one draft (Chromium: the second check
  sends the `draft_id` the first answered).
- **Consequences**: `api/cases/routine_drafts.py` (the rules, for the check and both writes);
  `RoutineCheckIn` and `PlaybookIn.draft_id` (`api/models/cases.py`); the store's
  `noc_draft*`; the tool's description, the MCP guide's step 12 and the routine guide's rules say
  *send the tree once*. Tests: `tests/lifecycle/test_noc_routine_draft.py` (the merge, the limits)
  and `tests/api/cases/test_noc_routine_drafts.py` (patched and stored by its draft, a change from
  the routine and the 409, a draft its author's alone, what is refused, twenty for a day). Schema
  57; the src, console and behaviour pins move.

## 540. Availability: watched from outside, backed up to a moment, and a database pair the appliance follows (unreleased)

- **Context**: the owner's request: phases 1 and 2 of `docs/plans/high-availability.md`, researched
  against December 2026 practice, with availability in the settings so the appliance itself can
  check and act. The appliance already restarted what crashed (the supervisor), sampled its CPU,
  memory, disk and processes, answered `/healthz` and `/readyz`, kept every accepted trap in a
  spool until classified (#450) and refused a second writer (#453). It could not say whether it
  **could be recovered** (no record of a backup or a restore), whether anyone **outside** was
  watching, or whether its database could fail over — one PostgreSQL, and a URL of one host. The
  plan's open question, *does asyncpg follow a multi-host URL?*, was answered by reading its code:
  yes (`target_session_attrs`, asyncpg #1071 / PR #1053), but a host that is silent
  rather than refused costs the full `timeout` each, and nothing reconnects a connection whose
  server went away.
- **Decision**:
  1. **Checks inside, in the settings** (`engine/operate/availability.py`): disk, spool, the newest
     good backup, the last restore drill, point-in-time recovery, the database's failover set-up,
     an outside monitor's last call, and each broker's silence. Each is `ok`, `warn` (also a
     banner line), `off` (not set up) or `unknown`. Their thresholds are an admin's, bounded, `0`
     turning a check off, audited (`/api/availability/thresholds`); a broker's silence alert is
     its own (`broker.silence_alert_s`, five minutes to seven days, off by default). Settings →
     System → **Availability** and each broker's **Availability** show them; the refresh runs
     once a minute under the supervisor, and on demand.
  2. **Watched from outside**: the appliance records each call to `/healthz`, `/readyz` and
     `/api/metrics` from another address and warns when they stop (a dead monitor is the outage
     nobody hears). `/api/metrics` is Prometheus text for a viewer token — the trap pipeline, the
     spool, the database's role and switches, backups, drills and every check.
     `deploy/monitoring/` is a Prometheus beside it: Blackbox on `/readyz`, multi-window
     burn-rate alerts on a 99 % SLO (the SRE workbook's 14.4× / 1 h and 6× / 6 h pairs), and
     alerts on backups, drills, the spool, the standby, and the Patroni cluster. `/readyz` answers
     503 while the appliance is connected to a standby: it can classify nothing there.
  3. **What could be restored is recorded** (migration `0058`): `backup_run`, append-only like the
     audit log, written by the appliance's own `backup`, by `availability record` (any tool:
     pgBackRest, WAL-G, Barman), and by the backup service through `record_backup_run` —
     `SECURITY DEFINER`, `recorded_by` the session's role, executable only by the role
     `NETCORENOC_DB_BACKUP_ROLE` names. `availability check-key` proves a key file kept apart is
     this database's by its identifier, never its value, and records that it did.
  4. **Backups with PostgreSQL's own tools**: `pg_receivewal` through a slot, **flushing each write**
     (`--synchronous`) — without it a 16 MB segment is fsynced only when it closes, and the lab
     showed 7 minutes and 3 MB not yet durable; a full `pg_basebackup` weekly and an
     **incremental** one nightly (PostgreSQL 17+, `summarize_wal`), each `pg_verifybackup`ed; a
     `pg_dump` nightly; and `netcorenoc-restore`, which combines the chain (`pg_combinebackup`) and
     recovers to a moment. Chosen over pgBackRest 2.60, WAL-G 3.0 and Barman 3.19 because the
     incremental backup they existed for is now in the server, and the database's own image already
     carries the tools: nothing else to install, patch or scan. A repository with retention
     policies, encryption and object storage is still theirs; their runs are recorded the same way.
     The slot is bounded (`max_slot_wal_keep_size` 4 GB) so a dead receiver cannot fill the disk.
  5. **The appliance follows the primary** (`store/failover.py`): it tries the URL's hosts one at a
     time for `NETCORENOC_DB_CONNECT_TIMEOUT_S` each and keeps the one that accepts writes; its
     connections set `TCP_USER_TIMEOUT` (`NETCORENOC_DB_TCP_USER_TIMEOUT_S`) and keepalives, so a
     silent server is given up in 30 s, not the kernel's 15 minutes (the advice cloud providers give
     for failover, e.g. AWS RDS). After a reconnect the readers are replaced, and the spool
     **replays what the old primary acknowledged but never shipped** — the batches commit
     asynchronously by design (#452), and the spool's cursor is committed in the batch's own
     transaction, so the database's cursor says exactly what it holds.
  6. **The pair** (`docker-compose.ha.yml`, `deploy/ha/`): Patroni 4.1.5 over three etcd 3.6
     members, one synchronous standby (`synchronous_mode`, not strict, so a lost standby does not
     stop writes), `failsafe_mode`, `pg_rewind`, the backup's slot permanent on both members, scram
     everywhere; HAProxy on Patroni's `/primary` for clients that cannot name two hosts. Every
     container runs as a non-root user with a read-only root, no capability and
     `no-new-privileges`; etcd is on an internal network; Patroni's packages are hash-pinned
     (`--require-hashes`) and copied from a Python image, with no package manager in the build;
     the passwords are generated into files and never reach an environment or a command line. The
     managed alternative is a provider's HA PostgreSQL in **session** mode (Supabase's pooler on
     5432): a transaction pooler would break the session advisory lock.
  7. **Found by the lab, fixed before it shipped.** A failover test that killed the leader lost
     **4 of 1 200** traps and took 62 s; one that froze it (`docker pause`) left the appliance
     stuck until the old primary woke. Each cause has a test that fails without its fix:
     - `rollback()` reconnected inside the engine's `except`, raised `NoServerError` while no host
       was writable yet, crashed the engine, and the supervisor's rewind set the in-flight records
       aside as poison. A rollback with no server to reach is now nothing to do; the next
       statement reconnects.
     - The supervisor took a lost database for a defect: a traceback each restart and an
       exponential wait to 30 s. A storage error is now **transient** — one log line (then every
       12th), a wait capped at 4 s, reset after a healthy minute — and sets nothing aside.
     - A failed transaction could leave the engine's memory ahead of the database; it is reloaded
       before the next one.
     - Another task's error could reconnect the shared writer, so the engine never saw a reconnect
       and never replayed: the spool now asks before **every** batch (answered at once when nothing
       reconnected).
     - A **frozen** primary answers nothing and closes nothing. A `command_timeout` was rejected:
       the retention `DELETE`s are not chunked and may legitimately run long. Instead a guard looks
       every 5 s: if the writer has been on the **same statement** at two looks **and** another
       host answers read-write, that connection is cut and the writer follows; a long statement on
       the real primary is never touched.
  8. **The console's values** read as text: `.set-value` was `inline-flex`, which trims the spaces
     around each text run and squeezes runs into columns, and `htm` drops the whitespace of a text
     run that starts with a newline — four new rows read `Primary· PostgreSQL` and
     `44m ago· pg_dump`, and a scan found four older ones (`policy.What`, `Defaultbroker's`,
     `3labelled`, `scorer.writebut`). A second template guard catches a value or inline element
     glued to the word after it; the comment blanking both guards share no longer eats `<//>`.
- **Measured** in the lab (one Docker host; 1 200 traps over 60 s each run, linkDown on 40 ports):

  | Run | Leader | New primary | Traps classified again | Traps |
  |---|---|---|---|---|
  | A1, before the fixes | killed | +28 s | +62 s | 1 196 of 1 200 (4 set aside) |
  | A2, A3 | killed | +28 s, +33 s | +36 s, +36 s | 1 200 of 1 200, none twice |
  | B2, before the guard | frozen | +24 s | after it woke (+90 s) | 1 196 of 1 200 |
  | B3, B4 | frozen | +26 s, +25 s | +28 s, +31 s | 1 200 of 1 200, none twice |

  The old primary rejoined through `pg_rewind` as the synchronous standby each time; the backup's
  receiver followed to the new primary on the same slot. A point-in-time restore (a full and an
  incremental base backup, then WAL) recovered to its target and opened on a new timeline in 2 s.
- **Open, the owner's to decide**: rotating `secret.key` and `secrets.key` (every sealed value and
  password hash is bound to them; today a leaked key means protecting the database and its
  backups); in production, the three hosts, etcd under TLS and a watchdog the lab could not have;
  chunking the retention deletes so a statement timeout could back the guard; and phases 3
  (two appliances) and 4 (a High availability page). *Since*: the rotation is ADR #544, the three
  hosts ADR #543, the batched sweep ADR #545; phases 3 and 4 stay open.
- **Sources** (December 2026): asyncpg 0.32 source and issue #1071 / PR #1053
  (`target_session_attrs`); PostgreSQL 18.7 documentation — incremental backup, `pg_combinebackup`
  (`--link` in 18), `pg_receivewal --synchronous`, `max_slot_wal_keep_size`, libpq multi-host
  URLs; pgBackRest 2.60.0, WAL-G 3.0.10 and Barman 3.19 release notes; Patroni 4.1.5 documentation
  (synchronous and quorum modes, `failsafe_mode`, the REST API's `/primary` for HAProxy);
  CloudNativePG 1.30; Supabase's Supavisor (session mode on 5432); AWS RDS guidance on client
  timeouts and dead connections after a failover; Google's SRE workbook, *Alerting on SLOs*;
  Gatus and Uptime Kuma as outside probes.
- **Consequences**: `store/failover.py`, `store/errors.py`, `store/availability.py`,
  `store/availability_cli.py`; `engine/operate/availability.py`; `api/settings/availability.py` and
  `metrics.py`; three console modules; `crosscutting/supervisor.py` (transient errors);
  `deploy/backup/`, `deploy/ha/`, `deploy/monitoring/`, `deploy/postgres/20-netcorenoc-backup.sql`
  and `pg_hba.conf`; `docker-compose.yml` (the `backup` service) and `docker-compose.ha.yml`;
  [`docs/runbook.md`](../runbook.md). Tests: `tests/store/test_failover.py` (the follower, the
  guard), `tests/api/settings/test_availability_api.py`, `tests/ingest/test_intake.py` (the
  replay and the transient stop), `tests/api/core/test_reliability.py` (the supervisor),
  `tests/ops/test_ha_deploy.py` (the overlay's hardening and guarantees), the template guard in
  `tests/ui/test_ui_invariants.py`. Schema 58; the src, console and behaviour pins move.

## 541. The pruning before Kubernetes: Python 3.14, PostgreSQL 17+, one Compose file, no legacy (unreleased)

- **Context**: the owner's request: Kubernetes becomes the production path (Helm, CloudNativePG,
  a 99.9 % target — [`docs/plans/kubernetes.md`](../plans/kubernetes.md)) without taking Docker
  away, and before that, a release that **prunes**: obsolete versions, a Compose file per
  situation, legacy paths for installs that no longer exist, and documents describing plans
  already implemented. And an admin who sees the whole configuration from Settings.
- **Decision**:
  1. **Python 3.14 only**: `requires-python >=3.14`, ruff `py314`, mypy 3.14, one CI test job.
     The proxy, and the four appliance modules `proxy/package.py` zips with it, stay **3.10+** on a
     customer's host: ruff's `per-file-target-version` keeps them so, and
     `tests/ingest/test_proxy_package.py` parses every zipped file as 3.10 — the formatter had
     rewritten two `except (A, B):` into PEP 758's bare form, a `SyntaxError` there.
  2. **PostgreSQL 17 or newer** (`MINIMUM_SERVER`, was 15): incremental backup needs 17's WAL
     summaries; 18.7 is what the images ship and CI installs from PGDG.
  3. **One `docker-compose.yml`**. Each situation is lines to uncomment, each ending in its tag:
     `# [managed-db]` (Supabase, RDS, Cloud SQL), `# [tls]`, `# [brokers]`, and the
     `# [high-port]` capability line. The test database is the `test` profile. Gone:
     `docker-compose.supabase.yml`, `docker-compose.test.yml`, `docker-compose.ha.yml` with
     `deploy/ha/` (Patroni, etcd, HAProxy), the lab's compose file and `Dockerfile.ne`. A
     database that fails over is now CloudNativePG or a managed service; the follower of a
     multi-host URL (#540) stays.
  4. **Legacy removed**: the SQLite importer (`db import-sqlite`, `store/importer.py`, the
     `db-import` service) — v0.30.0 users import from commit `e55975d` —, the start-up guards for
     `NETCORENOC_DB`, `OPTICORR_*` and `NETCORENOC_API_TOKEN`, the `snmpv3` extra
     (`cryptography` is a base dependency, so SNMPv3 privacy is always there and
     `v3-privacy-unavailable` is gone), `flake.nix`, and a vulture allowlist entry for SQLite.
  5. **Documents**: the implemented plans, `docs/ROADMAP.md` and `HANDOFF.md` deleted;
     `docs/architecture.md` rewritten as the current state; install, configure, runbook,
     troubleshoot, CONTRIBUTING and README brought to it. [`docs/record.md`](../record.md) lists
     each at `e55975d`.
  6. **Settings → System shows everything**: `/api/config` adds `effective` — every variable the
     process reads, its value and its origin (`default`, `env`, `admin`); secrets only as set or
     not, database URLs without the password — and `limits`, the container's CPU, memory and
     process limits and use from cgroup v2 (`resources.read_limits`). Changing a limit from the
     console waits for Kubernetes (stage 2): a narrow Role on the API, not a writable cgroup.
- **Tests removed with what they guarded**: `tests/store/test_import.py` (the importer),
  `tests/ops/test_ha_deploy.py` (the HA overlay), the lab-compose section of
  `tests/lab/test_lab.py`, the release-table checks of `tests/repo/test_documentation.py`
  (`docs/plans/releases.md`), and the `privacy_available` assertions. No test of a feature that
  remains was removed.
- **Measured**: a live run of the lab (two fibre cuts and repairs, `tests/lab/run_local.py --demo`)
  under coverage executes 43 % of the appliance; `engine/report/` (990 statements, offline reports
  for the CLI) and model fitting (`engine/model/*_fit.py`, about 800, run by site training) run in
  none of it. Both are candidates for a Kubernetes Job with its own CPU, apart from the receiver.
- **Consequences**: `pyproject.toml`, `Dockerfile`, `docker-compose.yml`, `Makefile`,
  `.github/workflows/ci.yml`; `crosscutting/settings.py`, `engine/operate/resources.py`,
  `api/access/admin.py`, `store/lifecycle.py`, `ingest/usm.py`; the console's `facts.js`;
  `docs/plans/kubernetes.md` (new). Tests: `tests/ops/test_deploy.py` (each tagged situation,
  uncommented, is a valid file), `tests/api/network/test_resources.py`, `tests/ops/test_main.py`,
  `tests/api/situations/test_api.py`, `tests/ingest/test_proxy_package.py`. The src, console and
  behaviour pins move.

## 542. Kubernetes: a leader and a standby, a chart, and traps taken in the order they happened (unreleased)

- **Context**: stage 2 of [`docs/plans/kubernetes.md`](../plans/kubernetes.md), with the owner's
  choices: a cluster managed **from inside and from outside** the network the NOC watches (an
  attack on the provider must not leave it blind), nodes on cgroup v2, CloudNativePG with three
  instances and a synchronous replica, backups through the Barman Cloud plugin to S3, GCS, Azure or
  an S3-compatible store on the organization's own servers (SeaweedFS: MinIO's community edition
  was retired), secrets from the organization's vault, traps over a UDP load balancer that keeps the
  device's address, and the console through Gateway API — **designed with great care**, and great
  care with the traps that raise a problem and the ones that say it is over. The target: 99.9 %.
- **Decision**:
  1. **A leader and a standby** (`engine/operate/takeover.py`, `store/standby.py`, migration
     0059). The schema's instance lock still decides who leads; with `NETCORENOC_STANDBY=1` a
     second appliance **waits** for it instead of stopping. While it waits it answers `/healthz`
     with 200 and everything else with 503 (`crosscutting/standby_http.py`), reports itself in
     `appliance_instance`, and **hands over what its own spool still holds** (`spool_handoff`, in
     the transaction that moves its cursor past it — once, and never replayed by itself again).
     It also waits out a database not up yet and a schema the migration Job has not created
     (`takeover.open_store`): a pod that exited on a first install would never be Ready, and an
     orchestrator that waits for it would never run the Job. After a database failover the
     standby does not try the lock for 30 s, so the leader keeps it.
  2. **The leader watches its own lead**: a heartbeat row, and a **step-down** (the process exits,
     its orchestrator restarts it as a standby) when it lost the lock or has not reached the
     database for `NETCORENOC_WATCHDOG_S` (the chart: 60 s, longer than a CloudNativePG
     failover). A partitioned pod must not go on receiving traps nobody classifies. The new leader
     ends what the previous one left running (agent runs, model searches) and drains what was
     handed over into its own spool. **Settings → System → Availability** shows the instances and
     hands over on purpose, after a step-up.
  3. **Traps in the order they happened** (`store/alarms.py`). A proxy's spool drained after its
     link came back, a standby's spool handed over, a batch replayed after a database failover:
     traps arrive out of order. A raise older than the alarm's last trap — a clear included, which
     sets `last_seen` to its own time — only counts; a clear older than the last raise does not
     close the alarm. Both compare times on **the receiver's clock**: a hand-clear (the
     appliance's clock) is never compared, so a proxy whose clock runs behind can never swallow a
     real new fault — at worst an alarm reopens, visibly. Each spool has its own cursor
     (`engine/operate/spoolid.py`), so two pods' volumes are never confused.
  4. **Both pods are Ready; a label says who leads.** Readiness is `/healthz`. The leader labels
     its own pod `netcorenoc-role=leader` and the others `standby` (only while its heartbeat is
     fresh); a standby labels itself `standby`. The Services select the label. A standby that was
     never Ready would stall a StatefulSet's rolling update and make the PodDisruptionBudget refuse
     every drain — the pattern CloudNativePG and Patroni use for the same reason. The pod's token
     may only `get` and `patch` the StatefulSet's own pods and `patch` their `resize`, by name
     (`crosscutting/kube.py`: no client library, the token re-read on every call).
  5. **The pods' size, edited in place** (the owner's choice). Settings → System → Availability
     saves CPU and memory (step-up, audited `instance.resize`); the leader applies them to every
     pod through `pods/resize` (in-place resize is GA since Kubernetes 1.35), keeping the
     Guaranteed QoS class, and re-applies them every 10 s (`engine/operate/pods.py`). The
     StatefulSet is not patched: the chart's value is the size a new pod starts at.
  6. **Behind a proxy**: `NETCORENOC_TRUSTED_PROXIES` names the proxies whose `X-Forwarded-For`
     and `X-Forwarded-Proto` are believed (normalised CIDRs, refused by name), so a sign-in is
     throttled and audited by the client's address, and the second-factor cookie is `Secure`
     behind TLS. uvicorn keeps an idle connection 75 s, longer than the Gateway's 60 s, so the
     proxy, never the appliance, closes one first. The URL helpers moved to `crosscutting/dburl.py`.
  7. **The chart** (`deploy/helm/netcorenoc`, Helm 4, Kubernetes 1.35+). A StatefulSet of two
     pods (parallel start, required anti-affinity, zone spread, restricted Pod Security, a volume
     each, retained); the key files and the runtime role's password **never generated by the
     chart** — External Secrets (immutable target, kept when the vault entry vanishes) or Secrets
     made with SOPS or Sealed Secrets; a CloudNativePG `Cluster` (no superuser, TLS-only `pg_hba`,
     the runtime role managed by the operator) with an `ObjectStore` and a nightly
     `ScheduledBackup` through the plugin; the migration Job as the schema's owner in a hook; the
     trap Service (`externalTrafficPolicy: Local`, source ranges; MetalLB on own servers); the
     PodDisruptionBudget; NetworkPolicies; and a ServiceMonitor on the leader's Service (a
     standby answers 503), a PodMonitor, the repository's alert rules with the SLO's budget, and a
     Probe. `values.schema.json` refuses a misspelt value.
  8. **Gateway API, two ways in** (`templates/gateway.yaml`, `templates/tls.yaml`): an internal
     and an external Gateway, each with its own load balancer, address, hostname and cert-manager
     certificate, one HTTPS listener and no plain-HTTP port; routes from the release's namespace
     only; `/api/events` never cut, everything else at 300 s; HSTS. With Envoy Gateway: TLS 1.2+,
     encoded slashes refused, slow requests cut (ClientTrafficPolicy); only the listed networks
     reach a route — required for the external one (SecurityPolicy); a connection refused retried,
     and the external way in rate-limited (BackendTrafficPolicy); the client's address kept
     (EnvoyProxy, `externalTrafficPolicy: Local`). The Gateway speaks TLS to the appliance and
     verifies it (BackendTLSPolicy, the release's own CA by default).
  9. **What the failover drills found, and the fixes** (the lab: `deploy/helm/lab`, three zones).
     *Make before break*: the old leader keeps its receiver until its successor's label holds the
     trap Service, and the Services publish addresses not yet Ready, so a switch leaves no moment
     with nobody listening. *Probes on a thread of their own* (`standby_http.ProbeServer`), whose
     socket uvicorn takes over: a takeover's first seconds block the event loop, and a probe that
     waits behind it restarts a healthy pod. *The hand-over drained on its own path*: the standby's
     spool was replayed through the proxy's intake and refused as unknown. *A clear before its
     raise* (migration 0060, `alarm_early_clear`): a clear that ends no alarm is kept for a while,
     and the older raise that arrives after it is stored already cleared. *The varbind profiler*
     scored every pair against every class on each flush, so after a takeover reloaded 8496 rows the
     leader's loop stopped 2.2 s every 7.9 s; it keeps an index per element and reloads at most the
     32 busiest rows per element and class (`varbind_profile.py`, `store/entities.py`). *A frozen
     node kept the lock for good*: its kernel still answers TCP keepalives, so neither the database
     nor the standby saw it go; the leader's writer session now carries `idle_session_timeout` and
     `idle_in_transaction_session_timeout` of `watchdog_s` (`store/db.py`), so the database ends a
     session silent that long and the lock goes with it — the leader is never silent that long while
     alive (its heartbeat), and the CLI's sessions do not carry it. *The Availability page under
     CloudNativePG*: replica lag read from the operator's `Cluster`, backup status from the plugin's
     `ObjectStore`, "N synchronous, a commit waits for K of them" from the quorum it reads
     (`availdb.py`), and `CONNECT` granted to the runtime role where `PUBLIC` lacks it
     (`store/privileges.py`).
  10. **A real restore through the chart** (`database.cnpg.restore`): the cluster bootstraps from
     the archive (`recovery` from the plugin, to a moment or the end of the WAL) instead of an empty
     database, the owner keeps its name with a new generated password, and the chart refuses an
     archive folder equal to the one restored from. A new install, because CloudNativePG reads the
     bootstrap once.
  11. **Measured** (lab, 10 trap pairs a second, a linkDown and its linkUp 0.5 s apart): leader
     pod deleted — direct UDP 4 of 400 raises lost, all in the 0.3 s MetalLB took to move the
     address; through a broker proxy none. Leader's node killed: lock at +2.0 s. Leader's node
     frozen: lock at +60.7 s (before the fence: never, until the node was back). Database primary
     deleted: nothing lost, the writer back at +8.3 s. Point-in-time restore into a new cluster:
     healthy in 61 s, matching its target; through the chart, 70 s. NetworkPolicy, enforced by
     Calico (kindnet cannot on a kernel without `CONFIG_NFT_QUEUE`) with egress restricted: the
     Gateway's proxies and the devices get in, a database pod, the other appliance pod and another
     namespace do not; the appliance reaches DNS, the database and the API server only, and a
     hand-over still relabels the pods.
- **Rejected**: one pod (an outage per node lost); readiness on the lock (above); the chart
  generating secrets (new ones on every GitOps sync, gone on uninstall — and the key files make
  the database readable); Ingress (ingress-nginx retired in March 2026); Gateway API for traps (UDP
  through a proxy loses the device's address, which the allowlist and each element's identity
  need).
- **Consequences**: `runner.py`, `main.py`, `crosscutting/settings.py`, `kube.py`, `dburl.py`,
  `standby_http.py`, `audit.py`, `audit_sections.py`, `rbac/settings_map.py`;
  `engine/operate/takeover.py`, `pods.py`, `spoolid.py`, `intake.py`, `availdb.py`,
  `availability.py`, `listening.py`, `occurrence.py`, `engine.py`, `engine_base.py`;
  `engine/correlate/varbind_profile.py`, `severity.py`; `ingest/worker.py`, `brokerports.py`;
  `store/standby.py`, `lifecycle.py`, `alarms.py`, `errors.py`, `db.py`, `cli.py`, `entities.py`,
  `privileges.py`, `retention.py`; migrations 0059 and 0060; `api/settings/availability.py`,
  `api/access/two_factor.py`; the console's `availcluster.js`; `deploy/helm/` (the chart and its
  lab); `docs/install.md`, `runbook.md`, `configure.md`, `troubleshoot.md`. Tests:
  `tests/store/test_standby.py`, `test_alarm_order.py`, `tests/ops/test_takeover.py`,
  `test_pods.py`, `test_availdb.py`, `tests/ingest/test_spoolid.py`, `test_varbind_profile.py`,
  `test_broker_intake.py`, `tests/correlation/test_state_clear.py`, `tests/repo/test_chart.py`,
  `tests/api/settings/test_availability_api.py`. Two `/api` routes (the hand-over, the pods' size)
  and one console module; the src, console and behaviour pins move.

## 543. Kubernetes the default; the signal flow kept whole through a pod, a node or the database going (unreleased)

- **Context**: the owner's third round on the Kubernetes branch: **Kubernetes as the default
  option**, documented in the README; the whole signal flow tested in the lab — traps, the
  buffer, the database, a situation confirmed and escalated to the NOC, the NOC's agent on Gemini
  3.5 Flash-Lite — with pods failing while the Broker works and while the NOC works a case; and
  the items ADR #540 left open (three hosts in production; rotation and the retention deletes are
  ADRs #544 and #545) and stage 3 of [`docs/plans/kubernetes.md`](../plans/kubernetes.md).
- **Decision**:
  1. **Kubernetes is the default installation** (`README.md`, [`docs/install.md`](../install.md),
     Kubernetes first); Compose stays the single-host path, and nothing in either is removed.
  2. **A run cut by its leader's stop is resumed.** Seen in the lab: a mention's run cut by the
     leader's pod going away was ended at the takeover and never answered. `end_interrupted` now
     returns the runs it ended, and `agent_loop.resume_interrupted` queues each one again on its
     case 5 s later (`TAKEOVER_RESUME_S`), within the hour's limit (ADR #520) and never on a
     resolved case. The resumed run is told its last one was cut and reads its own posts on the
     feed, so it carries on instead of posting again.
  3. **A run the database's failover cut is recorded and resumed.** A storage error under a run
     (`STORAGE_ERRORS`) ends it `failed` with a resume 10 s later (`DB_RESUME_S`); its outcome waits
     for a writable primary up to 120 s, backing off from 1 s to 8 s and replacing the lost
     connection. Before, the outcome was lost and the run stayed `running` until its time limit.
  4. **A stopping appliance stops its runs first** (`agent_loop.stop_runs`): its pod deleted, an
     upgrade or a hand-over cancels them, waits up to 5 s, and only then closes the store. Before,
     a run met the store already closed, recorded `AssertionError` as its failure, and the next
     leader — seeing a run that had ended — never resumed it. Cancelled, a run stays `running`;
     the next leader's takeover ends it and resumes it (2).
  5. **The database away answers 503, not 500** (`api/app.py`): a request that meets a failover
     gets `Retry-After: 5`, `Cache-Control: no-store` and one warning line, instead of a 500 and a
     traceback in the log. Any other error is still a 500.
  6. **A BGP session is its peer, an OSPF adjacency its neighbour** (`ingest/instance.py`, split
     from `receiver.py` at the 400-line guard). The instance was the first varbind's value —
     `bgpPeerState` is `idle` for every session — so the lab's three sessions down were one alarm,
     which the first recovery cleared. The rows of RFC 4273's `bgpPeerEntry`, Cisco's
     `cbgpPeer2Entry`, Juniper's `jnxBgpM2PeerEntry` and RFC 4750's `ospfNbrEntry` are now named by
     their index. `bgpEstablished` and `bgpBackwardTransition` (and the vendors' notification
     names) are a clear pair (`trappack.CLEAR_SWAPS`): a session coming back no longer opens an
     alarm of its own.
  7. **The chart**: `extraVolumes` and `extraVolumeMounts` (an egress proxy's CA, for the AI
     providers behind it; never a key file). The keys Secret stays **immutable**: a rotation
     deletes it and External Secrets writes it again ([runbook §7](../runbook.md)).
  8. **Production on three nodes** ([`docs/install.md`](../install.md)): etcd with mutual TLS,
     Secrets encrypted at rest through KMS v2, a hardware watchdog on each node and the kubelet's
     systemd watchdog — what the lab could not have — and CloudNativePG's isolation check with
     `failoverDelay` 0 beside the appliance's 60 s watchdog. A node gone for good: the
     `node.kubernetes.io/out-of-service` taint, then a local-volume instance rebuilt
     ([runbook §8](../runbook.md#a-node-that-is-gone-for-good)).
  9. **Releases and CI**: the release workflow lints and packages the chart beside the wheel;
     pushing it to an OCI registry is opt-in, and installing **by digest** is documented. A CI job,
     `kind` (`deploy/helm/lab/ci.sh`, `values-ci.yaml`), installs the chart into kind in three zones
     with Calico enforcing the policies, checks the leader serves and the policies refuse and let
     through what they must, and deletes the leader's pod: the standby must lead within 30 s.
  10. **Measured** in the lab ([`deploy/helm/lab/README.md`](../../deploy/helm/lab/README.md)):
     three `helm upgrade`s under 1 200, 750 and 1 500 traps through a broker proxy — none dropped;
     the leader deleted four times while the agent answered a mention and once while it worked an
     escalated case — each run ended and resumed (one not: the hour's three resumptions), and the
     case finished; the database primary deleted while the agent worked the case — recorded,
     resumed 10 s later, finished; the console open meanwhile — 503s only; a worker powered off and
     tainted — its pods deleted 10 s after the taint, ready 20 s after it came back; each zone
     drained in turn under 5 traps a second — 7 498 of 7 500 counted, two consecutive traps lost
     inside the appliance while the first zone drained, not explained yet; an hour's soak with a
     hand-over every 10 minutes and the primary deleted once — 18 000 of 18 000 counted, memory
     flat; the chart installed from a registry by digest, a wrong digest refused. No case opened
     twice and no agent post repeated after a resume.
- **Lesson**: a CloudNativePG switchover waits for the old primary's last WAL to reach the archive.
  With the object store in the cluster, draining the node that held both the primary and the
  store's only volume deadlocked: the store's pod could not move (local volume), so the archive
  failed and the switchover waited for it. The store goes outside the cluster, or on nodes never
  drained with the database's ([runbook §8](../runbook.md)).
- **Rejected**: resuming every cut run without the hour's limit (a run that stops the appliance
  would loop); a `preStop` sleep long enough for a run to end (runs take minutes, and a drain or
  an upgrade would wait for them); a 503 for every error (it would hide bugs); keeping the value
  as the instance and special-casing BGP per vendor (the index is what the MIB says names the row).
- **Consequences**: `engine/noc/agent_loop.py`, `engine/operate/takeover.py`,
  `store/standby.py`, `api/app.py`, `api/agents/agent_tools.py`; `ingest/instance.py` (new),
  `receiver.py`, `known_oids.py`, `trappack.py`; the chart's `values.yaml`, `values.schema.json`,
  `statefulset.yaml` and `externalsecrets.yaml`; `deploy/helm/lab/ci.sh` and `values-ci.yaml`;
  `.github/workflows/ci.yml` (the `kind` job) and `release.yml` (the packaged chart);
  `README.md`, `docs/install.md`, `runbook.md`, `operate.md`, `configure.md`, `troubleshoot.md`.
  Tests: `tests/api/agents/test_noc_resume.py`, `tests/api/core/test_reliability.py`,
  `tests/ops/test_takeover.py`, `tests/store/test_standby.py`, `tests/ingest/test_receiver.py`,
  `test_trappack.py`, `tests/correlation/test_scenarios.py`. No migration; the src and behaviour
  pins move.

## 544. Key rotation: previous keys read only, `admin rekey` re-seals, the audit chain checkpointed (unreleased)

- **Context**: every sealed value and every password hash is bound to `secret.key`, and every
  stored device credential to `secrets.key` (ADRs #453, #455). ADR #540 left their rotation open:
  a leaked key meant protecting the database and its backups, with no way to move to a new key.
- **Decision**:
  1. **A key file holds up to four keys, one a line** (`vault.MAX_KEYS`, `parse_keys`): the first
     is the key in use — every new seal, digest and pepper — the others **previous** keys, read
     only. A sealed value names its key (`kid`) and opens under it; an address lookup matches a
     digest made under any key. As Django's `SECRET_KEY_FALLBACKS` and Laravel's
     `APP_PREVIOUS_KEYS` do. `secrets.key` works the same way, and a credential lease signed under a
     previous key verifies until that key is removed.
  2. **Passwords name their key**: the `scrypt-p2` scheme carries the key's identifier;
     `scrypt-p1` (keyed, no key named) is tried under each key; a hash not made with the key in use
     is rewritten at its owner's next sign-in (`auth.needs_rehash`).
  3. **`python -m netcorenoc admin rekey`** (`engine/operate/rekey.py`, `store/keyring.py`), run
     beside the appliance once every process restarted with the new files — it refuses before
     (`ROTATION_META`, `SECRETS_ROTATION_META`, noted at start): it checks the audit chain under
     every key held and stops on a break; re-seals, 200 rows a transaction, every value a previous
     key sealed — personal data, authenticator secrets, `meta`'s secrets, the NOC's credentials
     (both layers, under a fresh data key) — and recomputes the address digests, leaving a value
     the appliance rewrote meanwhile; appends a **checkpoint** to the audit log sealed under the
     key in use; and records the key in use as the database's. `--status` only counts.
  4. **The audit log is never rewritten** (`audit_seal.py`): it is append-only, and rewriting its
     seals is what an attacker with the key would do. The checkpoint's hash commits, through the
     chain, to every row before it, so a row before the newest checkpoint is vouched for by the
     chain once the old key is gone.
  5. **What cannot be re-sealed is reported, never guessed**: a password (only its owner's next
     sign-in can) and a recovery code (a digest of a code nobody stored). Both keep working while
     the previous key is in the file; once it is removed, the report says which accounts need
     `admin reset-password` and which a new set of codes.
  6. **On Kubernetes** ([runbook §7](../runbook.md)): the keys Secret is immutable, so a rotation
     deletes it and External Secrets writes it from the vault again; the running pods keep the
     files they started with until their rolling restart, the standby first.
- **Measured** in the lab: both files rotated with the appliance running and the agent's Gemini
  key sealed; `admin rekey` re-sealed 5 values; the audit chain verified (81 entries, then 90 with
  the old key removed); sign-in rewrote the password; the agent was interrupted by the restart,
  resumed and finished; the console worked before and after.
- **Rejected**: re-sealing at start (a start that takes minutes, and a crash halfway leaves two
  keys in use with nothing recorded); rewriting the audit seals (above); a KMS envelope for every
  value (no KMS on the organization's own servers; a later option for a managed cluster).
- **Consequences**: `crosscutting/vault.py`, `secretbox.py`, `auth.py`, `totp.py`,
  `twostep.py`, `audit.py`, `audit_sections.py`, `audit_seal.py` (new); `store/keyring.py`
  (new), `sealing.py`, `second_factor.py`, `recovery.py`, `availability_cli.py`;
  `engine/operate/rekey.py` (new); `__main__.py` (`admin rekey`); `docs/runbook.md` §7,
  `security.md`, `configure.md`. Tests: `tests/security/test_key_rotation.py`,
  `tests/ops/test_rekey.py`, `tests/security/test_auth.py`, `test_recovery.py`. No migration.

## 545. The retention sweep, a batch at a time, each under a statement timeout (unreleased)

- **Context**: the retention sweep was one transaction inside the maintenance pass — a `DELETE`
  per table over everything past the bound, under the store's lock. After a long stop, an import
  or a shorter retention, that was millions of rows at once: the ingest path waited behind the
  lock, and because those statements could legitimately run for minutes, the writer could carry
  no statement timeout, which is why ADR #540 needed a guard for a frozen primary.
- **Decision**:
  1. **Batches** (`engine/operate/pruning.py`, `store/retention.py`): at most 1 000 rows a
     statement (`PRUNE_BATCH`), each batch its own transaction under the lock for that batch only,
     inside `SET LOCAL statement_timeout` of 5 s. A batch that times out is rolled back and the next
     one is half the size. The steps keep their order — situations, then the alarms they freed,
     the early clears, the quarantine — and a cursor remembers where a pass stopped.
  2. **A budget**: the sweep runs once a minute and stops after 5 s; the next pass goes on from
     the cursor, so a backlog drains over minutes without the lock ever held for more than a batch.
  3. The training dataset's sink is pruned 5 000 rows a statement a pass (`DATASET_BATCH`).
  4. `Store.prune` (the CLI, the tests) walks the same batches in one transaction.
  5. **The frozen-primary guard stays**: a statement timeout runs on the server, and a frozen
     server never fires it. A writer-wide `statement_timeout` is now possible — no statement of
     the appliance is meant to run long — but is not set: a timeout on the batch path is enough,
     and one on every statement would need every other path measured first.
- **Rejected**: partitioning the alarm tables by time (a `DROP` instead of a `DELETE`, but the
  situations link alarms across partitions, and a schema change for a sweep that batches solve).
- **Consequences**: `engine/operate/pruning.py` (new), `maintenance.py`, `engine.py`;
  `store/retention.py`, `dataset.py`. Tests: `tests/store/test_pruning.py` (any batch size
  collects what one sweep did; a pass out of budget stops and the next goes on; a batch past its
  timeout is walked again smaller; the timeout is the server's), `tests/dataset/test_dataset.py`.

## 546. Where a trap came from: a relay's device, the platform's own addresses, a state named in words (unreleased)

- **Context**: the owner's test on k3d, with `send-test-trap-v2.sh` (a DWDM incident: 17 events
  raised with `status` `ACTIVE` and cleared with `RESOLVED`, same event ID), and round 4's broker QA
  found four things wrong on the way in:
  1. **The device's address was the platform's.** k3s's ServiceLB (klipper-lb) and k3d's load
     balancer (an nginx) forward a UDP datagram from their own address, so traps were stored under
     `10.42.x.x` (pods) and `172.30.0.5`. Nothing said so: an operator saw devices that do not exist.
  2. **A relay could not be used at all.** A trap forwarded by `snmptrapd` or a concentrator comes
     from the relay; the device is in `snmpTrapAddress.0` (RFC 3584), which design rule #21 rightly
     refuses to trust from just anyone. And `instance.py` took that varbind for the alarm's
     instance, so every alarm forwarded from one device was the same alarm.
  3. **A clear named in words was not a clear the first time.** `StateClearLearner` learned a state
     varbind's clear value only after watching it alternate, so the script's 17 alarms stayed active
     (count 2) on a fresh appliance.
  4. **Broker QA**: conflict messages named no culprit ("conflict"); the new-broker wizard's *Next*
     stayed disabled without saying why; a 422 read `Value error, …`; the API reference did not say
     which routes need a lead (ADR #470); the Compose healthcheck spoke HTTP to an appliance serving
     TLS, so a TLS install was never healthy; and one *Resetting connection with an active
     transaction* in the log after a client left the live-events stream.
- **Decision**:
  1. **Trap forwarders** (`ingest/forwarders.py`, `snmpconf.py`): a list of addresses or networks
     (64 at most) an administrator runs as relays, one list for the appliance, edited on the Default
     broker's SNMP screen. A trap whose UDP source is in it is the device its last
     `snmpTrapAddress.0` names — a unicast address only. From any other source that varbind is
     ignored, so rule #21 holds: the device is the UDP source unless an administrator vouched for the
     sender.
  2. **The framing is never the instance** (`ingest/instance.py`): `snmpTrapAddress.0`,
     `snmpTrapCommunity.0` and `snmpTrapEnterprise.0` describe the delivery, not the fault. An
     SNMPv1 trap with nothing else keeps its old instance.
  3. **The platform's own addresses are called out** (`crosscutting/hostnet.py`,
     `engine/operate/trapsources.py`): Settings → Availability gains *Trap sources*, which compares
     the last hour's device addresses with this container's gateway and, on Kubernetes, this pod's
     network; a match warns, naming the address, the broker and the fix (`externalTrafficPolicy:
     Local` with MetalLB or a cloud NLB, Docker without the userland proxy, or the broker proxy).
     ADR #531's gateway detection moved there too, so both read one function.
  4. **A state named in words clears at once** (`engine/correlate/alternation.py`): a raise value
     among *active, raised, set, firing, problem, alarm, open, triggered* followed on the same
     varbind by one among *cleared, clear, resolved, recovered, inactive, closed, ok, normal* (whole
     value, any case) registers the clear on the first cycle. Any other pair is still learned from
     alternation.
  5. **A pooled connection goes back clean** (`store/handback.py`): the rollback that ends a
     `reading()` or `side_write()` block runs shielded from anyio's cancellation, and one that fails
     anyway — asyncpg refuses every statement while a cancelled query awaits the server's
     acknowledgement — discards the connection instead of returning it mid-transaction.
  6. **Broker QA's fixes**: each conflict names the holder ("port 1162 is taken by broker …", "…
     is already a range of broker …"); the wizard says what is missing beside *Next*; validation
     messages lose Pydantic's `Value error, ` prefix; the reference marks lead-only routes
     "(leads)"; the Compose healthcheck follows `NETCORENOC_TLS_CERT`.
- **Rejected**: trusting `snmpTrapAddress.0` from every source (anyone on the path could speak for
  any device); guessing relays (a forwarder is a trust decision, so an administrator makes it);
  PROXY protocol for UDP (klipper-lb and most UDP load balancers do not send it); a per-broker
  forwarder list (relays serve several networks; one list is one decision to audit).
- **Consequences**: `ingest/forwarders.py` (new), `receiver.py`, `instance.py`, `snmpconf.py`;
  `crosscutting/hostnet.py` (new); `engine/operate/trapsources.py` (new), `availability.py`;
  `engine/noc/providers.py`; `engine/correlate/alternation.py`; `store/handback.py` (new),
  `db.py`, `availability.py`; `api/settings/snmp.py`, `api/models/settings.py`,
  `api/brokers/brokers.py`, `broker_snmp.py`, `api/app.py`, `api/core/reference.py`; the console's
  `admin/parts/snmp.js` and `broker/parts/brokerwizard.js`; `docker-compose.yml`. Tests:
  `tests/ingest/test_forwarders.py`, `tests/ops/test_trapsources.py`,
  `tests/correlation/test_state_clear.py`, `tests/store/test_store_concurrency.py` (a block
  cancelled mid-query, by anyio and by asyncio), `tests/api/settings/test_snmp_api.py`,
  `tests/api/brokers/test_brokers_api.py`. No migration: the forwarders are a new key of the stored
  SNMP policy, empty by default. **`make eval` re-cut** (`eval/baselines/REBASELINE-LOG.md`): the
  two DWDM scenarios carry `snmpTrapAddress.0` on every trap, so two raises of one class on one node
  had been one alarm; they are two (distinct alarms 19 → 21), ARI 0.63 → 0.74 and 0.10 → 0.15,
  pairwise F1 up slightly; entity accuracy 0.368 → 0.333 only because its purity counts the same
  seven alarms over 21 instead of 19. No other scenario moved.
- **Verified**: the script on a broker by range (Compose, two device containers): 17 raised, 17
  cleared, the devices' own addresses. On k3d through the broker proxy, with the sender listed as a
  forwarder: devices `10.10.10.101` and `.102`, every alarm cleared. *Trap sources* warned on k3d
  (`10.42.2.23`, this pod's network) and stayed *ok* on Compose with the devices on their own network.

## 547. One command to install; Gateway API on every path, port 80 a redirect; k3s (unreleased)

- **Context**: the owner asked for an installer in the manner of Ollama's, rustup's or Claude
  Code's — one line, then choices: Compose or Kubernetes, a managed PostgreSQL such as Supabase,
  S3 for backups, a minimal k3s, a VPS with TLS and Cloudflare, the broker proxy — modular, not a
  script of thousands of lines. And to drop nginx for Gateway API, the community Ingress NGINX
  controller having been retired in March 2026. NetCoreNOC never used nginx: the chart serves the
  console through Gateway API (Envoy Gateway). The nginx lines the owner saw were **k3d's own load
  balancer** forwarding port 80, which no listener served.
- **Decision**:
  1. **`install.sh`** (repository root, POSIX `sh`): everything inside `main`, called on the last
     line, so a download cut short runs nothing; HTTPS with TLS 1.2+ only; the version is
     `NETCORENOC_VERSION`, else the latest release — checked against its `SHA256SUMS` — else the
     commit `main` points to; unpacked in `/opt/netcorenoc` (or `~/netcorenoc`), refusing a folder
     that is not a NetCoreNOC one, then `deploy/install/netcorenoc-install`.
  2. **`deploy/install/`**: the flow (`netcorenoc-install`: mode, the questions it needs, the
     plan, the confirmation, the work) and one module per concern (`lib/ui.sh`, `sys.sh`,
     `versions.sh`, `database.sh`, `backup.sh`, `exposure.sh`, `compose.sh`, `kubernetes.sh`,
     `k3s.sh`, `proxy.sh`). Modes: `compose`, `k3s`, `kubernetes`, `proxy`. Questions read the
     terminal (`/dev/tty`), so they work under `curl | sh`; `--yes` takes the defaults and every
     question has a flag; `--dry-run` prints every command and file and changes nothing. Secrets are
     typed or read from files, never flag values, written under `umask 077`, never printed. The
     chart still generates no secret: the installer makes them, as an operator would. Every version
     is pinned in `versions.sh`; the Compose options' images by tag and digest.
  3. **Port 80 answers a redirect** (`templates/gateway.yaml`): `gateway.<way>.httpRedirect` adds
     a listener on 80 whose only route returns `301` to HTTPS (and lets cert-manager's HTTP-01
     solver attach); on by default for the internal way in, off for the external. The
     ClientTrafficPolicy targets the HTTPS listener alone.
  4. **k3s**: Traefik and k3s's own Gateway API CRDs off (`--disable=traefik
     --disable=gateway-api-crd`: k3s v1.37 ships CRDs v1.7.0, which Envoy Gateway v1.9.0's install
     refuses), Envoy Gateway in, one instance of each, and traps through the broker proxy, because
     ServiceLB rewrites the source (ADR #546). The k3d lab (`deploy/helm/lab/k3d.yaml`) is that
     shape on three servers.
  5. **Releases** publish the source archive, `install.sh` and `SHA256SUMS`
     (`.github/workflows/release.yml`).
- **Rejected**: one large script (unreadable, untestable by part); secrets in flags (they reach the
  shell history and `ps`); a different Gateway API implementation per path, such as k3s's Traefik
  (two to test, and the chart's ClientTrafficPolicy is Envoy Gateway's); F5's NGINX Gateway Fabric
  or another as the default (any conformant implementation serves the chart; the lab tests one);
  generating the key files in the chart (ADR #542).
- **Consequences**: `install.sh`, `deploy/install/` (new); `deploy/helm/netcorenoc/templates/gateway.yaml`,
  `values.yaml`, `values.schema.json`; `deploy/helm/lab/k3d.yaml`, `values-k3d.yaml` (new);
  `.github/workflows/release.yml`; `.gitignore`; `pyproject.toml` (`shellcheck-py`, dev);
  `README.md`, `docs/install.md`, `troubleshoot.md`, `configure.md`. Tests:
  `tests/repo/test_installer.py` (shellcheck on every file; a dry run of each mode writes nothing
  and never prints a secret).
- **Verified**: a Compose install by the installer on this host, healthy over HTTPS; on k3d,
  `http://…:8080/` → 301 → 200 over HTTPS on every node, and the drills in the lab's README: a
  server killed (console back in about 10 s), the primary's server killed (28 s), all three killed
  for 61 s (back in 109 s); 4 500 traps sent through the proxy, 4 500 counted.
- **Sources** (December 2026): Kubernetes, [Ingress NGINX retirement](https://kubernetes.io/blog/2025/11/11/ingress-nginx-retirement/);
  CNCF, [Ingress NGINX retirement: experience from end users](https://www.cncf.io/blog/2026/04/02/ingress-nginx-retirement-experience-from-end-users/);
  [Gateway API v1.6](https://kubernetes.io/blog/2026/08/03/gateway-api-v1-6-release/);
  [Envoy Gateway v1.9](https://gateway.envoyproxy.io/news/releases/v1.9/);
  k3s, [Networking services](https://docs.k3s.io/networking/networking-services) (ServiceLB);
  [curl | bash invocation practices](https://pforret.github.io/curlpipebash/best-practices/invocation);
  [The curl | sh install line is a supply-chain decision](https://dstreefkerk.github.io/2026-06-the-curl-sh-install-line-is-a-supply-chain-decision/);
  the installers of [Ollama](https://ollama.com/install.sh) and [uv](https://astral.sh/uv/install.sh).

## 548. Deleting a person takes a step-up (unreleased)

- **Context**: round 4's QA found that removing a broker asks the admin to prove who they are (ADR
  #511) while deleting a person's account — sessions gone at once, the account not recoverable —
  asked for nothing beyond a click. The owner decided (2026-12-18): deleting a person takes a
  step-up too.
- **Decision**: `DELETE /api/users/{uid}` becomes `POST /api/users/{uid}/delete` with the step-up
  in its body (`StepUpOnly`: username, password, authenticator code), as the vault's and a broker's
  removals are (`api/access/users.py`). What the appliance would refuse anyway — your own account,
  the super admin, the last enabled admin, an account that does not exist — is refused **before**
  the step-up is asked for; the last-admin guard is checked again under the lock. A refused
  step-up is in the audit log (`user.delete`, `denied`) before the 403; the deletion's row carries
  the step-up's outcome. The console's *Delete this account* asks for the three fields beside the
  act (`admin/parts/people.js`).
- **Consequences**: a service token, which cannot step up, can no longer delete an account — as it
  cannot remove a broker. `crosscutting/rbac/route_map.py`, `api/core/reference.py`. Tests:
  `tests/api/access/test_people.py` (no step-up, a wrong password, the old verb, the deletion and
  its audit rows), `tests/security/test_last_admin.py`, `test_rbac.py`, `test_audit.py`; the
  behaviour record drives the route with the walk's own step-up.


## 549. Replies read by UID, read or not — and from Settings → Email's own inbox (unreleased)

- **Context**: the owner's report (2026-12-18): a customer update left through the appliance's
  Gmail (Settings → Email), the owner answered it from Outlook, and the answer never reached the
  case — *"é muito importante, pois assim os agentes de IA poderiam continuar trabalhando com o
  que eu respondi"*. Two causes in the code. **(a)** Settings → Email only sent: replies were read
  from a customer's own mailbox (ADR #481) and nowhere else, so a reply to an update the appliance's
  server carried went to an inbox nothing read. **(b)** A mailbox was read by `UID SEARCH UNSEEN`
  and each message marked `\Seen`: a reply a person opened before the next pass — a minute at
  most, and the owner's screenshot shows it opened in Gmail — was never read. Both reproduced
  against a real IMAP server (GreenMail 2.1.5): the old search returned the other message only.
  The owner's Gmail could not be read from the build sandbox — its proxy carries HTTPS on 443
  alone, not IMAPS on 993 — so the mechanism was proven on GreenMail, not on that mailbox.
- **Decision**: a mailbox is read the way RFC 9051 §2.3.1.1 and RFC 4549 §4.3 have a client
  synchronise: **by the UIDs after the last one examined**, while INBOX's `UIDVALIDITY` is the one
  recorded with that position (`crosscutting/inbox.py`, `fetch_new`, `Cursor`). INBOX is opened
  read-only (`EXAMINE`) and no flag is ever set: the people who read the mailbox see what they
  always saw. A position kept for another mailbox (a digest of server, port and account — never
  the address) or another UIDVALIDITY starts again from the last seven days; the Message-ID
  recorded with every message taken keeps one from being posted twice, and a copy of the NOC's own
  update in the inbox (the NOC copied itself) is known, not a reply. The position moves in the
  transaction that records the messages, so a pass that fails half-way reads them again. A
  customer's position is three columns of `noc_customer_mail` (migration 0061).
  **Settings → Email may name the same account's IMAP server** (`crosscutting/mailread.py`; the
  wizard's Replies box, Gmail's `imap.gmail.com` filled in): the same login — app password or
  Microsoft sign-in — reads its INBOX. That mailbox serves every customer and is often a person's
  own, so only the headers of a new message are read first and only one that names a case — the
  tag in its subject, or a reference to a message the appliance wrote, whose Message-IDs now carry
  the mark `.netcorenoc@` — is fetched whole; it is taken only from an address a customer of that
  case registered (`mail_loop._route`), and everything else is passed over and recorded nowhere.
  Settings → Email says whether replies are read, when, and what went wrong; a customer without a
  mailbox of its own says where its replies go. Outlook's rule of underscores above its `From:`
  block, and Gmail's attribution folded over two lines, now end the reply's text too.
- **Consequences**: replies reach the case whether or not anyone opened them first, through either
  mailbox; the appliance needs read access only. A mailbox reconnected after a week away misses
  what is older than seven days. Python 3.13+ verifies certificates strictly (`VERIFY_X509_STRICT`):
  a private IMAP server's certificate needs its key identifiers. Tests:
  `tests/api/customers/test_mail_replies.py` (an in-memory IMAP server, `tests/support/fakeimap.py`),
  `test_noc_customer_mail.py`; the lab's `labmail.py` serves UID ranges and headers.

## 550. A local Ollama: why it does not answer, said; a bridge named for the firewall (unreleased)

- **Context**: the owner's Ollama answered AnythingLLM in a container and not NetCoreNOC.
  AnythingLLM (`docker run`, the default bridge) reaches the host through `docker0`; NetCoreNOC's
  Compose network is a user-defined bridge, `br-` and twelve characters, and its packets reach the
  host on that interface. A host firewall that lets only `docker0` through to 11434 — a common
  NixOS line for such apps — drops them: reproduced in the lab, the default-bridge container got
  Ollama's answer and the appliance a timeout. An Ollama on 127.0.0.1 refuses both. "Connect
  Ollama" said only "No Ollama answered". On Kubernetes a pod has no `host.docker.internal`.
- **Decision**: the probe says **why** each address did not answer (`llm_http._why`: a timeout is
  something dropping the connection, a refusal is nothing listening there), and the console says
  what to change for the cause (`providers.ollama_cause`: `firewall` with the rule for NixOS, ufw
  and firewalld; `loopback` with `OLLAMA_HOST=0.0.0.0` for systemd and NixOS, and that Ollama has
  no password). The Compose network's bridge is named `netcorenoc0`
  (`com.docker.network.bridge.name`), so a firewall rule names it and survives the network being
  made again. The chart's `ollama.address` makes a Service `ollama` (no selector, one
  EndpointSlice) leading to the machine Ollama runs on — the name Connect Ollama already tries —
  and, with egress restricted, lets the pods reach it. The k3s installer fills it in when an
  Ollama on the node listens beyond loopback, and every installer warns about one that does not.
- **Consequences**: Compose v5 recreates the network on the next `up` (tested); its address range
  is kept. Ollama's own host check lets `host.docker.internal` and a Service name through when it
  listens beyond loopback (`allowedHostsMiddleware`, read in its source). Tests:
  `tests/api/agents/test_noc_ollama_native.py`; the chart's objects rendered in CI and probed from a
  pod in the kind lab.

## 551. The admin's own recovery address, asked at the first sign-in (unreleased)

- **Context**: the owner: an admin whose own address differs from the one Settings → Email sends
  from has, after losing the password, no way back — the bootstrap admin has no recovery address,
  and nothing asked for one.
- **Decision**: the forced first change asks for the person's own recovery address when the account
  has none: **required of an admin**, offered (optional) to anyone else (`api/access/auth.py`,
  `recovery_email` in the `must_change_password` answer, said only after the password is
  verified). A change without it, or with something that is not an address, is refused and the
  password change rolled back with it. The address is sealed like any other (ADR #453); the audit
  row says it was set, never what it is. Whoever may manage people (`users.manage`, the resolved
  capability, not the role's rank) and has none sees it in the bell, with a link to Your account.
- **Consequences**: the sign-in card carries a fourth field the first time. The last resort is
  unchanged: `netcorenoc admin reset-password` on the host. Tests: `tests/security/test_auth.py`.

## 552. The installer checks the host first, becomes root once, and speaks each distribution (unreleased)

- **Context**: the owner's runs on NixOS: `sudo curl … | sh` made only curl root, so the installer
  ran as the owner, asked every question and only then said "k3s needs root"; the proxy's address
  typed as `http://127.0.0.1:8080` became `https://http://127.0.0.1:8080`. Nothing checked what
  the host had, and nothing knew NixOS, Alpine or a firewall. A 2 MB wheel of shellcheck had been
  committed in `deploy/install` by mistake.
- **Decision**: right after the mode, a mode that changes the host (Compose, k3s, a proxy) starts
  the installer again as root through **sudo, doas or run0** — the order Tailscale's installer
  tries them — with the flags given, before another question; a cluster's mode stays the user's
  (their kubeconfig). Then `host::preflight` (`deploy/install/lib/host.sh`) checks what the mode
  needs, from `/etc/os-release`'s ID and ID_LIKE — Debian and Ubuntu, Fedora and RHEL with its
  rebuilds, openSUSE, Alpine (OpenRC, busybox), Arch, NixOS — and says each lack with the command
  that fixes it there; NixOS gets the configuration to add (`virtualisation.docker`,
  `services.k3s`), never an imperative install. It checks cgroup v2, a service manager (k3s takes
  systemd or OpenRC), ports from `/proc/net` (minimal systems have no `ss`), memory and disk, the
  firewall (k3s's documented rules for firewalld and ufw), SELinux (the files mounted into
  containers are labelled `container_file_t`) and a local Ollama (ADR #550). `--check` runs the
  checks alone. The proxy's address follows the proxy's own rule (https://, http:// for this host
  only, a bare IPv6 address bracketed) and is tried before anything is installed: a certificate
  this host does not trust asks for the CA, pointing at the Compose appliance's own when it is
  here. The wheel is gone, and a test keeps the folder text-only.
- **Consequences**: verified in containers of Ubuntu 24.04, Debian 13, Fedora 45, AlmaLinux 10.3,
  Rocky 10.3, openSUSE Leap 15.6, Arch and Alpine 3.25, and with a NixOS os-release; the k3s and
  proxy paths need a real systemd host, which containers are not. Tests:
  `tests/repo/test_installer.py` (the proxy's address, the escalation, NixOS's words, text only).

## 553. One k3s node installs at the first try, and a failed attempt is picked up by the next (unreleased)

- **Context**: the owner's k3s install on Ubuntu 24.04 (2 vCPUs, 4 GiB) stopped twice. Reproduced
  on a host of that size, six causes: CloudNativePG refused the Cluster (one instance with one
  synchronous replica); the rerun's `pre-upgrade` migrations waited for a database the first try
  never made; the appliance (2 CPUs), the database (1 CPU, 2 GiB) and two Envoy proxies (512 MiB
  each) did not fit the node ("Insufficient cpu"); `kubectl wait … node --all` ran before the node
  registered; the key files were letters and digits, which the vault refuses ("key 1 is not a
  base64 secret key"); and the trap said "stopped at line 13 (exit 0)", sys::run's own line.
- **Decision**: the chart writes `synchronous` only with more than one instance and refuses a
  `number` not less than `instances`. On k3s the installer reads the node's allocatable and, below
  4 CPUs or 7.5 GiB, sizes the appliance (500m, 768 MiB) and the database (500m, 1 GiB); one Envoy
  proxy (`gateway.envoy.proxyResources`, no PDB). Before `helm upgrade`, a release left behind is
  settled: mid-operation with a revision that ran, rolled back to it; never ran and no database,
  uninstalled (the namespace and its Secrets stay), its migrations' Job with it; never ran with its
  database, upgraded (the hook finds it). Keys are `sys::key` (32 bytes, base64); a Secret holding
  the earlier installer's refused keys is made again, anything else kept. The trap names the
  caller's file and line, the command and its status (`sys::stopped`); a chart that does not come
  up shows its pods, database, this attempt's warnings and the migrations' last lines. The host
  check says when Docker has no buildx (Ubuntu's `docker.io`), with the package; the image's apt
  step runs with `DEBIAN_FRONTEND=noninteractive`.
- **Consequences**: k3s asks for 2 CPUs and 4 GB (3 at the least), warns under 15 GB free. On a lab
  host of the owner's size (Ubuntu 24.04, 2 CPUs, 4 GiB), the previous installer stopped three
  times — the node race, the webhook, the hook — and this one, run once over what they left,
  installed (the console answering through the Gateway); on a fresh host, once and clean; a rerun
  changes nothing. Tests: `tests/repo/test_installer.py`, the CI chart job (renders, refusal).

## 554. The installer says what it does, why it stopped, and what comes next; it sizes the host for two years (unreleased)

- **Context**: the owner's k3s install of 0.30.0 succeeded, and its log showed what a person new to
  Docker and Kubernetes meets next. Every command's output scrolled past; `curl https://…` failed
  with "unable to get local issuer certificate", unexplained; the documented `kubectl logs -l … |
  grep bootstrap` found nothing (a label selector prints 10 lines); the chart's notes spoke of a
  standby that one replica does not have and of a load balancer the traps do not use. The owner
  asked for two ways to watch the install — one step a line, as `docker compose up` shows, with
  the probable cause of a failure, and a debug mode with everything — for first steps after Done,
  for the host to be sized for two years from the number of devices (Zabbix's table for
  comparison), for settings at install time, and for tests on Ubuntu and Debian servers. Decided
  with the owner: a helper command plus a guide (as `gitlab-ctl` and GitLab's "Steps after
  installing"); below the advice, warn and go on.
- **Decision**:
  - **Output** (`lib/ui.sh`): standard by default, one line a step with a spinner and its time,
    every command's output in `/var/log/netcorenoc/install-*.log` (0600, ten kept); `--debug` or
    `NETCORENOC_DEBUG=1` streams everything with each command and the step's clock, and crosses
    sudo as a flag. A failure prints the probable cause and what to do (`lib/diagnose.sh`: the
    failed step's output read against known causes — specific ones first, then the appliance's own
    last error, JSON or plain or a traceback's exception, then symptoms), the step's last lines and
    the log; when nothing matches, it says to run again with `--debug` (npm prints its debug log's
    path on failure; kubeadm suggests `--v=5`). What a container or a pod logged is shown with the
    first administrator's password masked.
  - **After Done** (`lib/finish.sh`, `netcorenoc-ctl`): `/etc/netcorenoc/install.conf` (data, read
    never sourced) and `netcorenoc` in `/usr/local/bin`: `status` (and `/healthz` asked as a browser
    would, certificate checked), `logs`, `password`, `ca [--install]`, `keys DIR`, `doctor`,
    `restart`, `url`, each printing the command it runs. Done lists the console, the sign-in, the
    certificate to trust, where traps go (SNMPv3 advised), the key files, the log and
    `docs/first-steps.md`, which explains each line and every hop's protection (NSA's 2026 SNMP
    guidance, CISA TA17-156A).
  - **Sizing** (`lib/sizing.sh`): `--devices N` (100 by default) picks a step — 50, 500, 2 000,
    10 000 devices; beyond, Kubernetes on three nodes — from measured figures (`tools/db_bench.py`:
    203.6 traps/s worst case, 4.2 CPU-s and about 3 KB a trap) and stated assumptions (200 traps a
    device a day, 7 days kept, 14 days of backups, 30 % spare). The host's CPUs, memory, disk, the
    disk's synchronous write time and NTP are checked against it and a shortfall is a warning.
    Compose's limits and the chart's database volumes follow the step; `net.core.rmem_max` is raised
    to the 32 MiB the trap socket asks for; containers' logs rotate (Docker's `local` driver).
  - **Settings** (`lib/settings.sh`): `--env NAME=VALUE` and an advanced step for fourteen settings
    the installer does not decide itself, each checked (addresses, numbers, ranges, the KPI pair)
    before anything is done; a secret, a port, a path or a role is refused. Kept in
    `settings.env`; Compose's override and the chart's values carry them. k3s's pod network is the
    trusted proxies' default.
  - Tests on lab hosts found and fixed: Docker Hub's "429 Too Many Requests" unrecognised; a
    failure reported twice (the EXIT trap's status re-entered the ERR trap); "the containers did
    not come up" said of a build that made none; Debian 13 told to install `docker-compose-v2`
    (Ubuntu's name; Debian's is `docker-compose`); a corrupt certificate kept, which stopped the
    appliance at its next start after an install that said Done (now checked, made anew, and its
    container recreated); terminal codes in `netcorenoc password`; `sysctl` exiting 0 on a refusal.
- **Consequences**: on Ubuntu 24.04 (Compose and k3s) and Debian 13 (Compose, started by an
  ordinary user through sudo) the installer ran to Done, a rerun kept the settings and changed
  nothing else, and each failure met on the way — Docker Hub's limit, a mirror the proxy refused,
  a certificate made unusable on purpose — was named by its probable cause. In the lab the
  appliance's image was laid over a prebuilt one (the sandbox's proxy forwards no plain HTTP, which
  Debian's mirror uses inside the build). Tests: `tests/repo/test_installer.py` (the causes, both
  modes and their log, the masked password, `--debug` through sudo, the helper, sizing, settings).

## 555. Two Kubernetes nodes ride out the loss of the worker; the installer shapes the release to the cluster it finds (unreleased)

- **Context**: the owner asked, before approving #554, for a critical scenario on real Kubernetes
  rather than k3s: two servers, Ubuntu Server 24.04 and Debian 13, a node powered off under load.
  The lab built it with kubeadm 1.37.0 (the Ubuntu node the control plane, untainted, the Debian
  node a worker), Calico 3.33, MetalLB 0.15.3 in L2 mode and local-path storage, and ran the
  installer's `--mode kubernetes` on it, unchanged, with 10 numbered traps a second straight at the
  trap address. What it found, in order:
  - **The install failed after 20 minutes**: the chart's three database instances need three nodes
    (one stayed Pending), and its sizes — 2 CPUs for the appliance, 1 for the database — did not fit
    beside a kubeadm control plane on a 4-CPU node ("Insufficient cpu"). The probable cause was
    named right; the shape was the chart's, not the cluster's.
  - **No trap arrived while the leader ran on the control plane**: kubeadm labels it
    `node.kubernetes.io/exclude-from-external-load-balancers`, MetalLB honours the label, and the
    trap Service keeps the devices' addresses (`externalTrafficPolicy: Local`), so only the
    leader's node may announce it. kubeadm and Talos document removing the label with the taint.
  - **The worker's loss cost 431 s and 4 310 of 6 000 traps**: the operators ran one pod each,
    all on the worker. Kubernetes evicts a pod from a silent node after 300 s; until CloudNativePG's
    operator ran again nothing promoted the replica, and the standby had no database to lead.
  - After the database's promotion the standby waited its grace (30 s, #542) for a leader that was
    gone with its node.
  - The control plane's loss stops everything: no API server, nothing is rescheduled or relabelled,
    and CloudNativePG's primary on the surviving node steps down within seconds because its primary
    lease cannot be renewed (it will not risk two primaries). The appliance spooled what it
    received for its watchdog's 60 s, then stepped down.
  - On the way, two causes the catalog did not know: Debian's containerd looks for CNI plugins in
    `/usr/lib/cni` (add-ons install to `/opt/cni/bin`), and "failed calling webhook … connection
    refused" (a pod network that does not cross nodes). And `kubectl rollout status` gives up at
    once on a Deployment past its progress deadline, so a rerun failed on an operator that had since
    started.
- **Decision**:
  - **The installer reads the cluster** (`k8s::_shape`): the nodes that take workloads (Ready, not
    cordoned, no NoSchedule or NoExecute taint) and what the smallest of them can still allocate —
    its allocatable less what its pods already ask for, this release's own aside, so a rerun
    measures as the first run did. One node: one of each (as k3s). Two: two appliance pods and two
    database instances, one of each on each node, with `dataDurability: preferred` — `required`
    would stop every write while the replica's node is down, and after a failover until the old
    primary returns (CloudNativePG documents `preferred` as the self-healing choice; a failover may
    then lose the last commits, which the spool replays). Three or more: the chart's. Below what the
    chart asks of one node (about 3.2 CPUs and 4 GiB) the pods are sized down, as #553 did for k3s.
    A two-node cluster is warned about the control plane.
  - **The operators survive a node**: with two nodes or more, CloudNativePG's operator and Envoy
    Gateway's controller run two replicas each, on two nodes where they can, through kubectl's own
    kustomize over the projects' manifests (a rerun applies the same). Both elect their leader
    through a Lease; CloudNativePG documents more replicas as its operator's high availability.
  - **The label is said, and offered**: a node that takes workloads but is excluded from load
    balancers is named, with the command; asked interactively whether to remove it (default no —
    the cluster's decision), never assumed.
  - **The standby's grace ends when the leader is gone** (`Standby.leader_gone`, which
    `store/standby.may_try` asks only during the grace): when no other appliance pod is Ready —
    its node stopped reporting, or it was deleted — there is nobody to leave the lock to. A leader
    that only lost the database stays Ready (`/healthz` answers while its process runs) and keeps
    its grace; not known is not gone.
  - Operators are waited for with `kubectl wait --for=condition=Available`, and a timeout prints the
    namespace's pods and latest warnings for the probable cause; the chart's failure is reported
    under its own step.
  - Not changed: the appliance's watchdog (60 s). Raising it would spool longer through a control
    plane's loss, and also leave a frozen leader holding the lock longer (#542's fence); that is a
    choice for the owner.
- **Consequences**: on two nodes the installer runs to Done in about a minute (operators on both
  nodes, one appliance pod and one database instance each). Powered off with the leader, the
  primary and both operators' leaders on it, the worker cost 110 s and 1 100 of 4 800 traps with the
  operators on both nodes, then **84 s and 813 of 4 800** with the grace ended: the floor is
  Kubernetes' own (the node controller's grace, 50 s) plus CloudNativePG's promotion (18 s). It came
  back with nothing lost. The control plane's node is the one two nodes cannot lose (2 396 of
  4 800, until 29 s after it returned): three control-plane nodes for that, and broker proxies at
  the sites, which lost no trap through any switch in the k3d drills (#546). In the lab, a container
  stood for each server: IP-in-IP was not available in its kernel (Calico routed directly), mounts
  were made shared and disk eviction thresholds lowered, and the control-plane images were loaded
  from a local copy (registry.k8s.io was not reachable). Found and left for the NOC QA round:
  Settings → Availability shows the reader pool's `synchronous_commit` (off, by design for its side
  writes), not what the spool's checkpoint commits with (on). Tests:
  `tests/repo/test_installer.py` (shapes, free capacity in every unit, the label, the operators'
  replicas, the causes), `tests/store/test_standby.py` and `tests/ops/test_takeover.py` (the grace).
  `takeover.py` stood at the 400-line guard, so the leader's watch (`Leader`) moved, unchanged, to
  `engine/operate/watchdog.py` in a commit of its own.

## 556. Settings → Availability draws where it runs, and each check carries the button that fixes it (unreleased)

- **Context**: the owner found the Availability screen hard to read for the person it is for, who is
  not an operator: cards of text (*Database failover*, *Outside monitors*, *Brokers*), half the
  screen empty, and an *Act now* that said what was wrong but offered nothing to press. Docker
  Compose, k3s and Kubernetes were all drawn the same way, so none of them showed what runs where.
  Headlamp's Map view (2025) and the owner's reference — the cluster, its nodes, the pods on each
  and their containers, nested — showed the shape a reader recognises.
- **Decision**:
  - **A picture first** (`ui/…/availtopo.js`): on Kubernetes the cluster (`k3s` named when the
    kubelets say so), a box per node (its OS shortened, *control plane* when it is one), the
    release's pods on each node and their containers; on Compose the containers in two columns, the
    appliances and then the database with what streams from it. On the left what feeds it: the
    brokers' traps and an outside monitor. Lines are the relations the server reports: the leader
    *writes* to the primary, the primary *streams* to each replica and to the backup service
    (*waits* when synchronous). Every box is a button whose name says its state in words; colour is
    never alone. The first thing shown is what needs attention.
  - **Details beside it** (`availdetail.js`): a click on a box shows what was a card — the
    database's failover and replicas, the monitors' calls and the address to give one, each broker's
    silence, a container's image, restarts and why it last stopped, a node's size and pressure, and
    the leader's hand-over and pod size (#542). No card of its own any more.
  - **One button per check that is not OK** (`engine/operate/availfix.py`, `availfixes.js`): *act*
    (the appliance does it now), *go* (the screen where it is set), *copy* (a server command, one
    click) or *monitor* (the address an uptime monitor should call). *Back up now*: on Kubernetes a
    CloudNativePG `Backup` (the chart's Role may `create` backups only); on Compose a request the
    backup service takes within 30 s (`backup_request`, migration 0062, taken once through
    `take_backup_request()`, SECURITY DEFINER, the backup role's only new grant). *Rehearse a
    restore* on Compose: the backup service restores the newest chain into a scratch folder, starts
    a server on it with no listener, reads the schema back, records the drill and removes the copy.
    Where the appliance must not act itself (it holds no Docker socket and no cluster-admin token),
    the button copies `sudo netcorenoc restore-drill`, `restart backup` or `reconfigure --backup s3`
    — new everyday commands. `POST /api/availability/act` is `config.write`, admin, audited
    (`backup.request`); asking twice while one waits is asking once.
  - **What the picture reads**: the appliance lists the release's pods by label and reads the nodes
    through a read-only `ClusterRole` (`rbac.nodes`, on by default; off, the nodes are named from
    the pods and their health is *unknown*, never drawn as healthy). A pod's environment, volumes and
    annotations are never read into it.
  - The screen spans the width the settings column leaves; the System → Availability note is one
    line.
  - Found by the round and fixed: the database detail showed the reader pool's
    `synchronous_commit` (off, for its side writes); it now shows the writer's, what the traps are
    committed with (#555). Compose names the appliance's container `netcorenoc`, not its random id.
- **Consequences**: in the Compose lab, *Back up now* ran an incremental base backup and a logical dump in 9 s and *Rehearse a
  restore* restored and read back 92 tables in 2 s; both turned their checks *OK*. The first drill
  found a real fault: a scratch server started with `max_connections=10` is refused recovery
  ("insufficient parameter settings") — the limits recovery checks now stay the primary's. Tests:
  `tests/ops/test_topology.py`, `tests/api/settings/test_availability_act.py`, the DOM tests in
  `tests/ui/test_settings_dom.py` (Compose and a three-node k3s cluster), `tests/store/
  test_privileges.py` (the backup role takes a request, once, and updates nothing) and the chart's
  render in CI (`rbac.nodes`).

## 557. Three k3s servers from one command each; the cluster's first server says what to run on the others (unreleased)

- **Context**: one k3s node is one point of failure, and the owner's NOC will run on three hosts of
  different families (Debian 13, Ubuntu Server, RHEL) on an internal network, set up by someone who
  is not a Kubernetes operator. k3s's own guidance for high availability with embedded etcd: an odd
  number of servers, the first started with `--cluster-init`, the others with `--server` and the
  cluster's token; flags such as `--disable` the same on all; TCP 6443 and 2379-2380 between the
  servers, 10250 and VXLAN (UDP 8472) between all nodes, never from outside (k3s docs, *High
  Availability Embedded etcd*, *Requirements*, *Networking services*, *Embedded registry mirror*).
- **Decision**:
  - **The first server** (`--mode k3s`) writes its k3s settings as a drop-in,
    `/etc/rancher/k3s/config.yaml.d/50-netcorenoc.yaml`: `cluster-init: true`, the components it
    disables, `embedded-registry: true`, and `node-ip` when given. A single node is therefore
    already a one-member etcd cluster that can grow; an older single node is converted by
    `reconfigure` (k3s moves SQLite to etcd on the restart).
  - **`sudo netcorenoc nodes add`** on the first server prints the one command to run on each other
    server (the installer fetched at the same version, `--mode k3s --join ADDRESS
    --join-token-file FILE`) and the cluster's token, marked secret, to put in that file. It then
    waits for three Ready servers and spreads the release over them (`reconfigure`: replicas,
    database instances and the anti-affinity follow the nodes, #555).
  - **A joining server** is asked for the token file and nothing else: no release, no database, no
    console settings — those live in the cluster. It checks it reaches the first server's 6443
    before installing, writes the token at 0600, the same drop-in with `server:` and `token-file:`,
    and waits for its own node to be Ready. `netcorenoc status` and `nodes` work on it;
    `reconfigure` refuses and names the first server.
  - **Images without a registry**: the appliance's image is tagged `netcorenoc.invalid/netcorenoc:…`
    and pinned in containerd; k3s's embedded mirror (Spegel) serves it to the other servers.
    `.invalid` never resolves (RFC 6761) and `disable-default-registry-endpoint` keeps k3s from
    trying it: the lab caught nodes asking the network for the first name, `netcorenoc.local`
    (mDNS's, which any machine could answer). A `registries.yaml` of the host's own is kept.
  - **The firewall**: firewalld (RHEL) gets the servers' subnet and the pod and service networks as
    trusted sources and 80/443/tcp, 162/udp open; ufw (Ubuntu, Debian when present) the same
    allowances. Asked once, shown in the plan.
  - **The host checks** warn of an unsynchronised clock (etcd and every certificate need the
    servers to agree), a hostname of `localhost` (two nodes of the same name are refused), RHEL 10
    without `kernel-modules-extra`, and SELinux enforcing (k3s's installer adds `k3s-selinux` from
    rpm.rancher.io; only then — elsewhere it is skipped). Diagnose names a duplicate hostname, a
    token from another cluster and an etcd peer port that is closed.
  - A secret the cluster already holds is created again only when its file is given again
    (`k8s::_fresh`): a rerun asks for none.
  - Kubernetes mode is unchanged: an existing cluster's nodes are its administrator's; `nodes add`
    prints the kubeadm guidance.
  - **The mirror heals itself**: k3s's embedded mirror (Spegel) does not recover from a start
    while the server it bootstraps from is unreachable — after the lab's power loss it stayed
    closed (TCP 5001, "image state tracker exited: provider manager closed" every second) on the
    two servers that came up first, until their k3s restarted; no upstream report was found. Every
    server gets `netcorenoc-mirror-check` (a systemd timer, every five minutes, a random delay of
    up to two): on a k3s up five minutes with 5001 closed it restarts k3s — the pods keep running —
    at most once an hour. The image's spread waits up to twelve minutes for a mirror that does so,
    remaking its pull pod every 30 s, before it names the server and the command.
- **Consequences**: the lab — three servers on one internal network (Debian 13 with firewalld,
  Ubuntu 24.04 with ufw, RHEL 10 from UBI with SELinux off), 4 GiB and 2 CPUs each:
  - the first server installed in about 4 minutes; the joins took 30 s (token file) and 28 s
    (token typed at the prompt); `nodes add` spread two appliances and three database instances,
    one per server; RHEL got the image through the mirror (284 MB in 2.4 s);
  - the leader's server lost for 3 minutes under traps: 3 600 of 3 600 stored, the standby leading
    in 5 s. The first server (leader, primary and the cluster's DNS) lost for 4 minutes, a second
    server's k3s restarted meanwhile: 4 200 of 4 200 stored; the replica promoted at +99 s, the
    standby leading at +107 s, the console away 0–110 s and 162–192 s (etcd lost its majority
    while two servers were down);
  - the same drill before two fixes lost 2 700 traps: a broker proxy's backlog went in one batch
    over the server's 2 000-record limit and was set aside whole (it is now split until the server
    takes it, and only a record the server cannot read is set aside), and the cluster's only CoreDNS
    was on the lost server (now one per server, three at most);
  - a power loss of the whole lab came back with no hand on it, apart from the mirror above;
  - CloudNativePG shows "Cluster is unrecoverable and needs manual intervention" for about 10 s while
    a replica rejoins, and "Failing over" until the old primary is back while the new one already
    serves: the console reads the instances, not that phrase; ServiceLB's status listed two of the
    three addresses while all three served 443.

## 558. On Kubernetes the site search runs as a Job, in a pod of its own (unreleased)

- **Context**: the site search (#413) fits in a child process of the leader, so on Kubernetes the
  fit and the trap receiver share the leader pod's CPU limit, and a fit can slow classification
  (the plan's open item: "site training as a Job"). Kubernetes' answer for finite work is a
  `batch/v1` Job: its own requests and limits, `activeDeadlineSeconds`, `backoffLimit`,
  `ttlSecondsAfterFinished`; a ValidatingAdmissionPolicy (CEL, GA since 1.30) can hold a create
  right that RBAC cannot limit by name to one shape.
- **Decision**:
  - The chart renders the search's Job as a template (a ConfigMap, JSON) and mounts it in the
    appliance (`NETCORENOC_SEARCH_JOB`). With it, the leader's runner (`engine/model/search_job.py`)
    creates one Job per run, named `<release>-search-<run>` so a new leader finds the old one's,
    with the run's label, argument and a deadline of the budget plus 15 minutes; it reads the
    template again for each run.
  - The Job runs `python -m netcorenoc search run <id>`: the same `site_search.Runner`, in the pod,
    to the run's end — rows, trials, judgement, `model_version`, the run's status. It never
    activates the model. It reads an admin's stop from the database every two seconds; a
    `SIGTERM` (a drain, a deleted Job) ends the run as `failed`, saying so, and keeps no model
    fitted in a hurry.
  - The leader fails the run when Kubernetes says the Job failed (its reason: a deadline, a lost
    pod), when it ended without writing a result, or when it was deleted by hand; a stopped run's
    Job still active a minute later is deleted (`Background`).
  - The pod: the appliance's image and runtime role, an account of its own with no token and no
    Role, `restricted` security context, requests 250m/1Gi and limits 1 CPU/1Gi, and a preference
    for a node the leader is not on. A NetworkPolicy lets nothing in and, with egress restricted,
    only DNS and the database out.
  - The appliance's Role gains `create`, `get` and `delete` on Jobs; the admission policy refuses
    any Job its account sends that is not the template: the release's image and the search
    command, the search's account without a token, the database's two Secrets and nothing else
    mounted or read into the environment, no host namespace, no privilege.
  - Compose and a chart with `search.job.enabled: false` keep the child process; a template that
    cannot be read is logged and the search runs in-process.
  - **No Kubernetes call under the ingest lock**: the leader's runner makes its API calls in a task
    of its own, and the next tick writes what it found; the first lab run made them under
    `store.lock` every 5 s.
  - **The league's judge recomputes only when something it judges on changed** (labels, members,
    champion, pin, which members are over the latency budget): `choose` is deterministic, and the
    lab measured 21 s of it on 24 000 labels at the leader's 500m, every five minutes — the
    receiver fell 13–30 s behind each time, with or without a search. Its rows are built off the
    event loop, and the shadow fit runs half a period after it, never on the same tick.
  - The Job prefers a node without the leader, then one without the database's primary.
- **Consequences**: the lab — three k3s servers (2 CPUs, 4 GiB), the leader's pod at 500m, 20 traps
  a second through a broker proxy, a search of 24 000 labelled rows and 6 minutes of budget:

  | Phase | Oldest trap waiting | p95 at the end | Over the KPI target | Trials |
  |---|---|---|---|---|
  | traps only, before | 13 s (the judge) | 7.5 s | 0 | — |
  | search in the leader's pod | 104 s | 103 s | 5 782 | 24 |
  | search as a Job | 30 s (the judge) | 1.9 s | 0 | 56 |
  | search as a Job, the judge fixed | 3.4 s | 1.6 s | 0 | 56 |

  The leader stayed near 300m of its 500m while the Job used a whole core on another server
  (noc-1: neither the leader's nor the primary's). The admission policy admitted the template and
  refused ten altered Jobs (another name, image, command, account, a token, the keys' Secret, a
  Secret in the environment, the host's network, privilege, a second container). Tests:
  `tests/model/test_search_job.py` (the leader against a fake API server; the Job's side running the
  real search, a `SIGTERM`, the lock), `tests/model/test_league.py` (the judge recomputes only on a
  change), the chart's render in CI.

## 559. Every layer in folders by subject, every screen in a folder of its own (unreleased)

- **Context**: `store/` held 49 modules side by side, `crosscutting/` 25, `ingest/` 15 and
  `ui/app/` 41 beside `views/<plane>/parts/`, a folder of 114 parts whose names alone said which
  screen each belonged to. `noc_`, `mw_` and `maintenance_` prefixes did a folder's work, and the
  console's test of 4 800 lines and 480 lines of pinned hashes inside a test did the same to
  `tests/`. #536 had already done this for `api/`.
- **Decision**: moves only, as #536 — nothing rewritten, names kept but for a prefix the folder now
  says (`store/noc_cases.py` → `store/noc/cases.py`).
  - `store/`: `core`, `situations`, `learning`, `network`, `maintenance`, `access`, `noc`,
    `upkeep`, `cli`. `crosscutting/`: `identity`, `rbac`, `shaping`, `auditing`, `mailing`,
    `sealing`, `process`. `ingest/`: `wire`, `vocabulary`, `pipeline`.
  - `ui/app/`: `core`, `shell`, `signin`, `widgets`, `charts`, and `views/<plane>/<screen>/` with
    the screen and the parts only it uses.
  - `migrations/` stays flat and its files untouched: each installed database holds their SHA-256,
    and the runner reads that one folder. It gains an index (`README.md`) and a guard: gapless
    numbers, one file each — the runner would skip the second in silence — and no change after
    release.
  - `tests/`: the console's test is one module per screen; the byte pins are files under
    `fixtures/`, rewritten by `make pins`.
  - `eval/` and `tools/` keep their layout: their paths are commands people type and guides quote,
    and nine tools with a table are not a tree to search.
- **Consequences**: an import of a moved module changes; the package's own API (`netcorenoc.store`,
  the CLI, the HTTP surface) does not — the behaviour record differs only in the moved files' paths.
  History (the changelog, these entries, `docs/analysis/`) keeps the paths it was written with.
  A database whose address is a socket or a loopback reads "postgres" on Availability, not its
  address, which also makes that record the same on every developer's machine.

## 560. One set of versions, tested and shipped: `uv.lock`, and the trap decoder declared (unreleased)

- **Context**: the image installed `.[noc,agents]` and CI installed `.[dev]`, each resolving the
  newest release of everything on the day it ran. What a customer ran was not necessarily what the
  suite had passed on, no file named it, and Dependabot could only move floors. Reading the 2026
  advisories against the tree found one that mattered more than its place in the list: `pyasn1`
  decodes every trap — bytes any host can send to UDP 162 — is called directly by
  `ingest/wire/receiver.py` and `usm.py`, and was not declared. Seven denials of service were
  published against it in 2026 (CVE-2026-30922, -59884 to -59886, -119194 to -119197), the last
  fixed in 0.6.5.
- **Decision**:
  - `pyasn1>=0.6.5` is a dependency; `setuptools>=84.1` (GHSA-xmj3-9gf7-h52w); every other floor is
    the release this version is tested with.
  - `uv.lock` holds the exact version and hashes of all 94 packages. The image exports it and
    installs with `--require-hashes`; CI and contributors run `make install`; `make lock` re-resolves.
    uv is a build tool here: nothing of it is in the running image, and `pip install .` still works.
  - Actions at their current majors, by commit: checkout 7.0.1, setup-python 7.1.0,
    action-gh-release 3.1.1. The base image is Python 3.14.11.
  - Dependabot follows the lock (`uv`), groups minor and patch releases and waits seven days before
    a version update; a security update waits for nothing. It applies its own labels: two that the
    file named did not exist in the repository.
- **Consequences**: two builds of one commit carry the same packages. A dependency reaches users only
  through a commit that changed the lock, and the suite runs on exactly that. PostgreSQL stays on
  its Alpine 3.24 build: 3.25 changes ICU, and with it the collation version of every existing
  database — a migration, not a bump. The platform's own pins (Envoy, cert-manager, the operator)
  move together after the lab passes, as `deploy/helm/lab/README.md` says.

## 561. Signing in is one card that never scrolls, asking one thing at a time (unreleased)

- **Context**: the first sign-in put the password card and the whole enrolment — QR code, recovery
  codes, checkbox, code — side by side. At 1768x892, an ordinary laptop, the second panel ran past
  the window and its last field, the code, was below the fold. The forced change asked again for the
  username and one-time password typed a second earlier. A wrong code answered *"Your session has
  ended. Sign in again."*: the client words every 401 that way, and dropped the server's *"That code
  is not right. 4 more tries."*
- **Decision** (replaces the layouts of #446 and #482, not their rules):
  - One centred card for every step; the second step takes the first one's place. The product's
    column of text goes: somebody signing in already has the product.
  - The first time is three stages with a mark each — **Scan, Recovery, Code** — one on screen. The
    sixth digit submits. "I've kept them" opens once the codes were copied, saved or shown, in place
    of a checkbox that recorded a claim.
  - The forced change shows who is signing in and asks only what is new.
  - Three heights in the stylesheet: ordinary, `short` (680 px) and `flat` (480 px, a phone on its
    side, two columns). `100svh`, so a phone's address bar is counted.
  - A 401 before a session exists is the server's sentence (`signingIn`), never an ended session.
- **Consequences**: measured in Chromium, all ten states at eight sizes from 1768x892 to 320x568 and
  667x375: none scrolls. The server's contract is untouched — the challenge, its five tries and the
  codes shown once are #482's. Password managers file the new password under the right name.

## 562. The proxy is one command with its token in it, and one script of its own (unreleased)

- **Context**: the owner installed the first proxy from the broker's page and it never started. The
  Docker recipe was five commands, one of which wrote the token by hand; the page printed
  `'ncp_…'` for it, so the file held an example, and the container stopped and was restarted for
  ever on *"this is not a proxy token"*. The page said only *Waiting for its proxy*. There was also
  no way to install the proxy without reading how the rest of NetCoreNOC is installed.
- **Decision** (replaces the recipes of #527 and #512; the program and its protocol are theirs):
  - **One command, complete.** The page gives a line with the real token, for Linux, Docker or
    Windows, and the address this console is open at, which can be corrected in place. It never
    prints a placeholder. Under it, the path of a trap — devices, proxy, NetCoreNOC — turns green as
    each step works: the proxy now calls the moment it starts, not a minute later.
  - **One script of its own**, `src/netcorenoc/proxy/install_proxy.sh`, served by the appliance as
    `/proxy/install.sh` and fetched from the repository for *only the proxy*. It asks for what is
    missing, uses systemd or Docker as the host has, tests every step, and run again it upgrades
    with nothing typed. The *program* always comes from the appliance, so the two always agree.
  - **The token is an environment variable, never an argument**: `ps` shows the second to every
    user of the host. It reaches a container through standard input into its volume.
  - **A wrong token never stops the proxy.** The file is read at use: the proxy starts, receives and
    stores traps, says what is wrong, and `netcorenoc-proxy token` replaces it with no restart. An
    example is recognised as one. A wrong *setting* still stops it, once: exit 2 is not restarted.
  - **A certificate the appliance signed itself is pinned.** `/proxy/ca.pem` publishes it with the
    SHA-256 of its public key; the command carries that key for curl and for the installer, which
    then trusts that certificate alone. The page reached the admin over their own session, so it
    vouches for the key as #527's hashes did for the files — which every download is still checked
    against. A CA's certificate is never offered: a pin on it would break at its renewal.
  - **UDP 162 in a container.** It starts as root with three capabilities, binds, and becomes uid
    10162 with none before it reads a packet. A port above 1023 is never root. The redirect rule
    and port 1162 of #527 are gone from the guide.
- **Rejected**: a short-lived enrolment code exchanged for the token (a second secret and a public
  route to redeem it, for the same exposure: whoever reads the line can redeem it first); an image
  in a public registry (a customer's host often reaches the appliance alone, and it would drift
  from it).
- **Consequences**: the token can stay in a shell's history. The page's command is for the moment it
  is shown, the bare one asks on the terminal, and *New token…* ends either. Verified on a host with
  systemd and one with Docker, over HTTP on loopback and HTTPS with a self-signed certificate: about
  8 s from the paste to the first call; a new token taken up live; a cut-short script runs nothing.

## 563. A stop loses no trap, and a lone replica stops at once (unreleased)

- **Context**: on k3s, a pod deleted while 120 traps a second arrived lost 41 of 3,000, and the web
  took 23 s to come back. The worker was cancelled in the middle of a trap it
  had taken off the queue; that trap was neither classified nor on disk. It is the likely cause of the
  two traps the zone drill of #543 lost; that drill was not run again.
- **Decision**:
  - **What is in hand is finished.** A cancelled worker leaves the traps it holds in `in_hand`; the
    stop classifies them first, then the queue, within `STOP_GRACE_S`. A write already sent to the
    database is awaited to its end (`crosscutting/process/finish.py`), never abandoned halfway.
  - **A replica alone does not linger.** The 20 s a receiver stays open after its web closes is for
    the load balancer to move the traffic to another replica. With `replicas: 1` there is none, so
    it only delayed the next pod: it stops at once.
  - **A backlog handed over is drained batch after batch.** Another pod's spool was read at one
    batch per tick, 250 traps a second; now a full batch is followed by the next at once.
  - **The proxy tries again within 10 s**, not 30, and paces what it kept, 0.1 s between batches: a
    backlog no longer earns itself HTTP 429 from the appliance it has just found again. A server that
    says nothing for 10 s is asked again too: a pod that dies with a batch in hand held it for 30.
  - **A proxy's batch in flight is answered.** The process that spools it stops first, and nobody
    answered for it: the web server waited 3 s, cancelled the request, and the proxy was told HTTP
    500. What was sent before the stop is acknowledged as that process ends, and what comes after is
    refused at once (503: the proxy keeps it).
- **Consequences**: measured on k3s, 1,600 traps at 200/s through a proxy, the pod deleted halfway:
  after a graceful delete and a forced one every trap is classified, once, with no 429; the web is
  back in 11.0 s and 7.6 s. `kill -9` still depends on the spool, as #452 says.
- Tests: `tests/ingest/test_stop.py`, `tests/ingest/test_ingest_process.py`,
  `tests/ops/test_takeover.py`, `tests/ingest/test_proxy_forwarder.py`.

## 564. A screen asks only what it cannot guess (unreleased)

- **Context**: every screen was driven in a real browser, following a trap — brokers by port, range
  and proxy, situations, a case, its customer, routines, agents, people — at 1280 and 390 px, light
  and dark. The numbers were right and the screens said too much: forms of fifteen fields for one
  answer, a sentence under each tile, empty tables with headings over nothing, a review step
  repeating what had just been typed, a removal pressed twice before it asked for its proof.
- **Decision**:
  - **A default is shown, not asked.** What a form can guess is a closed part (`widgets/fold.js`):
    its mark, its name, and the value it holds. A field refused inside one opens it. Hiring an agent
    asks for its name; the connected AI provider, its model and its place are already chosen. A
    broker is added on one screen (amends #494's three steps).
  - **An empty screen is one sentence and the button for what comes next**, with the mark of its
    kind. A customer added opens its page; a provider connected offers to hire; a situations list
    with nothing new links to the pending and the open.
  - **A number is where it is used.** The situations' counts are on their tabs, not on tiles above
    them. The ranking of assets shows every severity when nothing is that severe and nobody chose
    one: it said *none* over eight active alarms. The catalogue opens on the vendors seen.
  - **Work before the explanation of it.** Learning puts the judgements waiting first and the
    diagram of how they teach the models under them (amends #484's order).
  - **A removal asks for its proof on the first press**, the consequence still first.
  - A run that succeeded says how many of its tool calls were refused.
- **Bugs found on the way**: a second scroll bar over blank space on every long screen (a visually
  hidden label placed against the document); a customer's handle breaking a word at each accent
  (`s-o-joa-o`); copy buttons with the same name for a screen reader; `#/people` with no id saying
  *No such person* (it opens your own account).
- **Rejected**: a guided tour (a layer of text over a screen that still needs explaining); a
  component library (the console has no build step, and these are five rules, not widgets).
- Tests: `tests/ui/test_screens_dom.py`, `tests/ui/test_stylesheet.py`.


## 565. The README shows the product working, for five minutes, on the page itself (unreleased)

- **Context**: the README carried a five-second GIF and a link to a one-minute video
  (#479). GitHub does not play a video file of the repository inside a README, so what a visitor saw
  was the five seconds, of a console three redesigns old: no installation, no failover, no Broker,
  no team, one agent. Beside it, two documents had outlived their purpose: a plan for Kubernetes that
  is built, and a page of *open* findings where 106 of 116 entries were closed.
- **Decision**:
  - **One film, in the page** (`docs/media/film.webp`): an animated WebP, which GitHub shows
    since August 2025, plays in the README without a click. It follows one night: a fibre is cut and
    450 traps become one situation (the first five seconds), then the installation, the Broker, the
    NOC. A visitor who asks their system for less motion sees a still (`film-poster.webp`). It is
    kept under 10 MB: GitHub sent a 12 MB one as a plain download, without its image type.
  - **Everything in it is the product running**, on a simulated network with invented names. The
    numbers are measured: 3,000 traps sent and 3,000 stored with the leader killed under load; 450
    traps, 76 alarms, one situation; the case worked by an open model (gpt-oss 20B) on the same
    machine. What is not real time is said: the waits are cut, and the past week behind the KPIs
    was simulated with a scripted model.
  - **What the small model could not do is in the film, not hidden.** On four CPUs it took two
    hours and several runs: it left tier 1 unsolved, and once at tier 2 it named a lease it did not
    have. It finished when the team gave it a routine that reads both ends in one call (#492), and
    its customer update blamed one end until a person corrected it. The lab's model server wrote the
    header of each tool call and showed a lease by a short name, since the model garbled both. That
    is the case for routines with a small model, for a short lease name in the product, and for a
    person before the customer.
  - **What made it stays outside the repository**, as #479 decided: a page drawn at exact instants
    by a browser, encoded with FFmpeg. No tool of it is a dependency or a file here.
  - **A finding leaves `docs/findings.md` when it is closed** (amends #197, which kept the entry).
    Ten are open; the others are read with the command at the top of that page. Five of those marked
    open were already repaired, checked against the code: F56, F99, F100, F116 and F123.
  - **A plan leaves `docs/plans/` when it is built**; the folder's page keeps what is open.
- **Rejected**: the video as a link (a click almost nobody makes); a video dragged into the README
  editor, which does get a player, but lives outside the repository, is limited to 10 MB on a free
  plan, and only a person signed in can upload it; AVIF, five times smaller, which GitHub does not
  list as supported.

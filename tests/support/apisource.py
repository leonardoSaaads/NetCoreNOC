"""The source text of the whole `netcorenoc.api` package, for the tests that scan it (v0.7.2).

Four v0.7.1 guards read `api.py`'s **text** rather than its behaviour: F28 (no role comparison
outside `rbac.py`), F34 (every mutating route below admin resolves scope), F39 (every mutating
handler reaches the transaction helper), and the scorer-panel caveat wording. When `api.py` became
the package `api/` in v0.7.2, `inspect.getsource(netcorenoc.api)` started returning only
`__init__.py` — so all four would have kept passing against almost no source at all, which is the
worst way for a guard to fail. This module gives them back their corpus (DECISIONS #84).

Two properties make it safe to rely on:

* **Order is fixed and meaningful.** Modules are concatenated infrastructure-first and then in
  *route registration order*, which is the order `create_app` calls the `register()` functions.
  The scanning tests slice a handler body as "from this decorator to the next one", so the
  concatenation order has to be the registration order for those slices to mean what they meant
  when everything was one file.
* **An unplaced module is an error, not a silent omission.** A new module under `api/` fails here
  until someone decides where it belongs in the order — the alternative is a guard that quietly
  stops covering the file somebody just added.
"""

from __future__ import annotations

from pathlib import Path

import netcorenoc.api

PKG_DIR = Path(netcorenoc.api.__file__).resolve().parent

# Infrastructure first, then the route groups in the order `create_app` registers them.
#
# **v0.16.2: paths relative to the package, not bare basenames** (DECISIONS #278, F98). The route
# modules moved to `api/routes/`, and the walk below moved with them — see `modules()`.
MODULE_ORDER: tuple[str, ...] = (
    "__init__.py",
    "core/context.py",
    "models/__init__.py",
    "models/maintenance.py",
    "models/decider.py",  # v0.26.0: the decider, autonomy and search request models
    "models/restructure.py",  # v0.29.0: move, merge, split and the answer to a proposal
    "models/settings.py",  # v0.30.0: the SNMP receiver, outgoing email, recovery by email
    "models/noc.py",  # the NOC plane: the vault, custodians and agents, leases (ADR #454)
    "models/cases.py",  # NOC cases and their feed (ADRs #459-#461)
    "models/agents.py",  # the NOC's agents and case routing (ADRs #465-#467)
    "models/customers.py",  # the customers' books (ADR #473)
    "models/brokers.py",  # the brokers and a remote proxy's batch (ADR #494)
    "models/brokeraccess.py",  # ADRs #612, #613: a broker's access, and lending it
    "models/people.py",  # ADR #533: an account's and a profile's bounds, off `models.py`
    "models/sso.py",  # ADR #570: the identity provider's configuration and a sign-in's start
    "models/plugins.py",  # ADR #579: a customer's plugin, as its screen sends it
    "models/sla.py",  # ADR #587: a customer's service level, and one circuit's outage
    "models/records.py",  # ADR #611: how long a customer's closed cases are kept
    "core/public_paths.py",  # v0.26.0: the unauthenticated-path allowlist, off `declare.py`
    "core/reference.py",  # v0.30.0: one sentence per route, for the API reference
    "core/reference_sso.py",  # ADR #570: the same, for single sign-on and SCIM
    "core/reference_plugins.py",  # ADR #579: the same, for a customer's plugins
    "core/reference_brokers.py",
    "core/reference_circuits.py",  # ADR #587: the same, for its circuits and service level
    "customers/plugin_view.py",  # ADR #579: a plugin as the console sees it
    "customers/plugin_desk.py",  # ADR #581: who may do what to one
    # v0.26.0: the shipped model as the console sees it, off `learning/decider.py`
    "learning/shipped_view.py",
    "learning/league_view.py",  # v0.27.0: the league as the console sees it (ADRs #423, #427)
    "network/mw_shape.py",
    # v0.22.0: the trap-list parser the catalogue's import route calls.
    "network/catalogue_import.py",
    "core/governance_cache.py",
    "core/advisor_gate.py",  # ADR #519: an advising agent's refusals, which the perimeter imports
    "core/perimeter.py",
    "core/ratelimit.py",  # ADR #508: the perimeter's token bucket, split at the size guard
    "core/denied.py",  # ADR #611: what a refused attempt is called in the log
    "core/body_limit.py",  # v0.28.0: the request-body ceiling, wrapped by the perimeter
    "core/declare.py",
    # v0.16.7 (F115): the live statistics payload, which `situations/read.py` and
    # `situations/events.py` both publish and both used to assemble for themselves. It sits
    # before `app.py` because it is a helper the route modules import, not a registration.
    "access/quarantine_view.py",  # ADR #516: the refused datagrams, grouped and explained
    "situations/livestats.py",
    "brokers/broker_token.py",  # ADR #511: a proxy token, made by two route modules
    "core/broker_view.py",  # ADR #496: a read narrowed to one broker's network, for the read routes
    # ADR #511: the step-up, for the vault and for a broker's irreversible acts
    "core/stepup_gate.py",
    # ADRs #570-#574: a browser sent to the provider and back, a provider's person here, what SCIM
    # does to people and groups, and the mail an emergency sign-in sends.
    "access/sso_flow.py",
    "access/sso_people.py",
    "access/scim_people.py",
    "access/emergency.py",
    "noc/noc_gate.py",  # the vault's custody and lead gates, which the NOC route modules import
    "cases/case_view.py",  # how a case and its feed read, shared by both case route modules
    "cases/headlines.py",  # ADR #589: the bell's few words for each warning
    "cases/case_mentions.py",  # ADR #518: what a mention on a case's feed does
    "cases/people_view.py",  # ADR #522: the people a reader limited to some customers may be shown
    "cases/routine_access.py",  # ADR #501: who may read which routine, and how one reads
    "cases/routine_drafts.py",  # ADR #539: a routine's draft, kept while its author checks it
    "cases/case_close.py",  # the broker's half of resolving a case
    # ADR #473: how a customer's book reads, shared by its three route modules
    "customers/customer_view.py",
    "customers/circuit_views.py",  # ADR #614: how circuits are now, for one reader
    "brokers/lending.py",  # ADR #613: a broker's access, lent to a step of its customer's
    # ADRs #465-#467: an agent's identity and views, the in-process call, the MCP protocol and
    # tools, and the `claude` adapter — helpers the route modules and the runner import.
    "agents/agent_hire.py",
    "agents/agent_scope.py",  # ADR #515: the customers an agent serves, in its row and its scope
    "agents/agent_settings.py",  # ADR #531: what an admin sets on an agent, checked
    "agents/agent_view.py",
    "agents/asgi_call.py",
    "agents/mcp_schema.py",
    "agents/mcp_tools.py",
    "agents/mcp.py",
    # ADR #471: what both in-process adapters share, and the OpenAI-compatible one; ADR #537: what
    # keeps each turn of their runs small.
    "agents/agent_context.py",
    "agents/agent_tools.py",
    "agents/agent_openai.py",
    "agents/agent_runtime.py",
    "app.py",
    # ADR #536: the domain packages, each importing its own route modules for `app.py`.
    "core/__init__.py",
    "web/__init__.py",
    "access/__init__.py",
    "situations/__init__.py",
    "learning/__init__.py",
    "network/__init__.py",
    "settings/__init__.py",
    "noc/__init__.py",
    "cases/__init__.py",
    "agents/__init__.py",
    "customers/__init__.py",
    "brokers/__init__.py",
    "web/stylesheets.py",  # ADR #504: the console's stylesheets, in cascade order
    "web/compress.py",  # ADR #538: the modules and stylesheets gzipped, nothing else
    "web/modules.py",  # the console's modules, by folder
    "web/static.py",
    "access/auth.py",
    # ADR #482: the sign-in's second step, registered right after the first.
    "access/two_factor.py",
    "situations/read.py",
    # v0.16.0: the five operator gestures, in the order `create_app` registers them — the three
    # that assert something about a grouping, then the two that assert nothing about one.
    "situations/lifecycle.py",
    # v0.27.0: an operator's answer to a pending proposal, registered right after the gestures.
    "situations/proposals.py",
    "situations/related.py",  # ADR #489: the merge picker's candidates
    "situations/annotate.py",
    "situations/operate.py",
    # ADR #499: one person's customers, written by `users` and `governance`
    "access/scope_subject.py",
    "settings/signin_flows.py",  # ADR #510: Microsoft sign-ins in progress, held by the server
    "access/users.py",  # ADR #453: the account routes, split from `admin` in the same order
    "access/admin.py",
    "access/people.py",
    "learning/scorer.py",
    "learning/promotion.py",
    "learning/models.py",
    # v0.26.0: what decides links, autonomy, the search, the judge — registered after the models.
    "learning/decider.py",
    "access/governance.py",
    "access/audit.py",
    # v0.21.0: the maintenance-window resource and the two readable resources it is
    # written against, in the order `create_app` registers them.
    "network/maintenance_ops.py",
    "network/maintenance.py",
    "network/inventory.py",
    # v0.22.0, in the order `create_app` registers them.
    "network/host.py",
    "network/activity.py",
    "network/elements.py",
    "network/cables.py",
    "cases/attention.py",
    "network/catalogue.py",
    "situations/events.py",
    # v0.30.0, in the order `create_app` registers them.
    "settings/snmp.py",
    "settings/email.py",
    "settings/mail_signin.py",  # ADR #510
    "access/recovery.py",
    "web/apidoc.py",
    # The NOC plane (ADRs #454-#458), in the order `create_app` registers them.
    "noc/secrets.py",
    "noc/noc_access.py",
    "noc/providers.py",
    "cases/cases.py",
    "noc/noc_overview.py",
    "cases/case_feed.py",
    "cases/case_files.py",
    "cases/case_attach.py",
    "cases/case_email.py",  # ADR #500
    "noc/noc_exec.py",
    "cases/routine_tools.py",  # ADR #533: the guide, a draft's check, a run asked for
    "cases/playbooks.py",
    "agents/agents.py",
    "cases/case_agents.py",
    # ADR #473: the customers' books.
    "customers/customers.py",
    "customers/customer_docs.py",
    "customers/agent_release.py",  # ADR #515
    "customers/circuit_live.py",  # ADR #614: before `/circuits/{circuit_id}`
    "customers/circuits.py",
    "customers/customer_brokers.py",  # ADR #613
    "customers/sla.py",  # ADR #587
    "customers/records.py",  # ADR #611
    "customers/customer_mail.py",
    # ADRs #579-#583: each customer's plugins.
    "customers/customer_plugins.py",
    "customers/plugin_runs.py",
    "cases/case_plugins.py",
    "cases/case_signals.py",  # ADR #606: what a case's devices logged
    "cases/case_tickets.py",  # ADR #584
    "customers/customer_mailbox.py",  # ADR #510
    # ADR #494: the proxy's door before `POST /api/brokers/{broker_id}`, which would read it.
    "brokers/broker_ingest.py",
    "brokers/broker_gnmi.py",  # ADR #612: the gNMI collector's door
    "brokers/brokers.py",
    "brokers/broker_admin.py",  # ADR #511
    "brokers/broker_snmp.py",  # ADR #525: each broker's own SNMP policy
    "brokers/broker_signals.py",
    "brokers/broker_syslog.py",
    "brokers/broker_access.py",  # ADRs #612, #613: its own access, and the share
    "web/own_certificate.py",  # ADR #562: what `/proxy/ca.pem` answers
    "web/proxy_download.py",  # ADR #512: the proxy and its installers, public downloads
    "settings/availability.py",  # ADR #540: the checks, thresholds, records, broker silence
    "settings/metrics.py",  # ADR #540: the Prometheus exposition
    # ADRs #570-#574, in the order `create_app` registers them.
    "access/sso.py",
    "settings/sso.py",
    "access/sign_in_way.py",
    "access/scim.py",
    "agents/mcp_endpoint.py",
)

#: **The floor a subset must not be able to clear** (F98).
#:
#: It was 60 000, chosen when `api.py` was 79 179 bytes in one file — and by v0.16.1 the seven
#: NON-route modules were 74 398 characters on their own. So a walk that lost every route module
#: would still have cleared the floor by 24 %, and all four scanning guards would have gone on
#: passing over a corpus containing no routes at all. That is exactly the move v0.16.2 makes, and
#: it is why both halves are repaired here rather than only the walk: a floor a subset can clear
#: is not a floor.
#:
#: 150 000 is above the machinery (74 398) plus any one route module, and comfortably below the
#: real total, so it fails on a walk that lost the routes and does not fail on an ordinary edit.
MIN_SOURCE_CHARS = 150_000


def modules() -> list[Path]:
    """Every ``.py`` in the package **and its subpackages**, in `MODULE_ORDER`.

    **`rglob`, not `glob`** (F98). The non-recursive walk this used until v0.16.2 would have
    dropped all twelve route modules the moment they moved into `api/routes/` — silently, because
    the unplaced-module check below compares against the same walk, so a module out of the walk's
    reach is not *unplaced*, it is *invisible*.
    """
    present = {str(path.relative_to(PKG_DIR)) for path in PKG_DIR.rglob("*.py")}
    unplaced = sorted(present - set(MODULE_ORDER))
    if unplaced:
        raise AssertionError(
            f"module(s) under netcorenoc/api/ missing from apisource.MODULE_ORDER: {unplaced}. "
            "Add them where they belong in the registration order, so the source-scanning "
            "guards keep covering the whole package."
        )
    return [PKG_DIR / name for name in MODULE_ORDER if name in present]


# The scanning guards slice a handler body as "from this decorator to the next one". The last
# handler in the corpus has no next one, so the concatenation ends with a decorator-shaped
# terminator: the final slice then runs to the end of the real source, which is exactly the same
# tight body every other slice gets. Without it the guard raises ValueError on whichever module
# happens to sort last — a guard that breaks on a reordering it should not care about.
TERMINATOR = "\n    @route.__end_of_package__\n"


def api_source() -> str:
    """The concatenated source of the `netcorenoc.api` package, terminator included."""
    text = "\n".join(path.read_text(encoding="utf-8") for path in modules())
    assert len(text) >= MIN_SOURCE_CHARS, (
        f"the api package source is only {len(text)} characters — a scanning guard running "
        "against this would be vacuous"
    )
    return text + TERMINATOR

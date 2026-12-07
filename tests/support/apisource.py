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
    "context.py",
    "models.py",
    "models_maintenance.py",
    "models_decider.py",  # v0.26.0: the decider, autonomy and search request models
    "models_restructure.py",  # v0.29.0: move, merge, split and the answer to a proposal
    "models_settings.py",  # v0.30.0: the SNMP receiver, outgoing email, recovery by email
    "models_noc.py",  # the NOC plane: the vault, custodians and agents, leases (ADR #454)
    "models_cases.py",  # NOC cases and their feed (ADRs #459-#461)
    "models_agents.py",  # the NOC's agents and case routing (ADRs #465-#467)
    "models_customers.py",  # the customers' books (ADR #473)
    "models_brokers.py",  # the brokers and a remote proxy's batch (ADR #494)
    "models_people.py",  # ADR #533: an account's and a profile's bounds, off `models.py`
    "public_paths.py",  # v0.26.0: the unauthenticated-path allowlist, off `declare.py`
    "reference.py",  # v0.30.0: one sentence per route, for the API reference
    "shipped_view.py",  # v0.26.0: the shipped model as the console sees it, off `routes/decider.py`
    "league_view.py",  # v0.27.0: the league as the console sees it (ADRs #423, #427)
    "mw_shape.py",
    # v0.22.0: the trap-list parser the catalogue's import route calls.
    "catalogue_import.py",
    "governance_cache.py",
    "advisor_gate.py",  # ADR #519: an advising agent's refusals, which the perimeter imports
    "perimeter.py",
    "ratelimit.py",  # ADR #508: the perimeter's token bucket, split at the size guard
    "body_limit.py",  # v0.28.0: the request-body ceiling, wrapped by the perimeter
    "declare.py",
    # v0.16.7 (F115): the live statistics payload, which `routes/read.py` and
    # `routes/events.py` both publish and both used to assemble for themselves. It sits
    # before `app.py` because it is a helper the route modules import, not a registration.
    "quarantine_view.py",  # ADR #516: the refused datagrams, grouped and explained
    "livestats.py",
    "broker_token.py",  # ADR #511: a proxy token, made by two route modules
    "broker_view.py",  # ADR #496: a read narrowed to one broker's network, for the read routes
    "stepup_gate.py",  # ADR #511: the step-up, for the vault and for a broker's irreversible acts
    "noc_gate.py",  # the vault's custody and lead gates, which the NOC route modules import
    "case_view.py",  # how a case and its feed read, shared by both case route modules
    "case_mentions.py",  # ADR #518: what a mention on a case's feed does
    "people_view.py",  # ADR #522: the people a reader limited to some customers may be shown
    "routine_access.py",  # ADR #501: who may read which routine, and how one reads
    "case_close.py",  # the broker's half of resolving a case
    "customer_view.py",  # ADR #473: how a customer's book reads, shared by its three route modules
    # ADRs #465-#467: an agent's identity and views, the in-process call, the MCP protocol and
    # tools, and the `claude` adapter — helpers the route modules and the runner import.
    "agent_hire.py",
    "agent_scope.py",  # ADR #515: the customers an agent serves, in its row and its scope
    "agent_settings.py",  # ADR #531: what an admin sets on an agent, checked
    "agent_view.py",
    "asgi_call.py",
    "mcp_tools.py",
    "mcp.py",
    # ADR #471: what both in-process adapters share, and the OpenAI-compatible one.
    "agent_tools.py",
    "agent_openai.py",
    "agent_runtime.py",
    "app.py",
    "routes/__init__.py",
    "stylesheets.py",  # ADR #504: the console's stylesheets, in cascade order
    "routes/static.py",
    "routes/auth.py",
    # ADR #482: the sign-in's second step, registered right after the first.
    "routes/two_factor.py",
    "routes/read.py",
    # v0.16.0: the five operator gestures, in the order `create_app` registers them — the three
    # that assert something about a grouping, then the two that assert nothing about one.
    "routes/lifecycle.py",
    # v0.27.0: an operator's answer to a pending proposal, registered right after the gestures.
    "routes/proposals.py",
    "routes/related.py",  # ADR #489: the merge picker's candidates
    "routes/annotate.py",
    "routes/operate.py",
    "scope_subject.py",  # ADR #499: one person's customers, written by `users` and `governance`
    "signin_flows.py",  # ADR #510: Microsoft sign-ins in progress, held by the server
    "routes/users.py",  # ADR #453: the account routes, split from `admin` in the same order
    "routes/admin.py",
    "routes/people.py",
    "routes/scorer.py",
    "routes/promotion.py",
    "routes/models.py",
    # v0.26.0: what decides links, autonomy, the search, the judge — registered after the models.
    "routes/decider.py",
    "routes/governance.py",
    "routes/audit.py",
    # v0.21.0: the maintenance-window resource and the two readable resources it is
    # written against, in the order `create_app` registers them.
    "routes/maintenance_ops.py",
    "routes/maintenance.py",
    "routes/inventory.py",
    # v0.22.0, in the order `create_app` registers them.
    "routes/host.py",
    "routes/activity.py",
    "routes/elements.py",
    "routes/attention.py",
    "routes/catalogue.py",
    "routes/events.py",
    # v0.30.0, in the order `create_app` registers them.
    "routes/snmp.py",
    "routes/email.py",
    "routes/mail_signin.py",  # ADR #510
    "routes/recovery.py",
    "routes/apidoc.py",
    # The NOC plane (ADRs #454-#458), in the order `create_app` registers them.
    "routes/secrets.py",
    "routes/noc_access.py",
    "routes/providers.py",
    "routes/cases.py",
    "routes/noc_overview.py",
    "routes/case_feed.py",
    "routes/case_email.py",  # ADR #500
    "routes/noc_exec.py",
    "routes/routine_tools.py",  # ADR #533: the guide, a draft's check, a run asked for
    "routes/playbooks.py",
    "routes/agents.py",
    "routes/case_agents.py",
    # ADR #473: the customers' books.
    "routes/customers.py",
    "routes/customer_docs.py",
    "routes/agent_release.py",  # ADR #515
    "routes/circuits.py",
    "routes/customer_mail.py",
    "routes/customer_mailbox.py",  # ADR #510
    # ADR #494: the proxy's door before `POST /api/brokers/{broker_id}`, which would read it.
    "routes/broker_ingest.py",
    "routes/brokers.py",
    "routes/broker_admin.py",  # ADR #511
    "routes/broker_snmp.py",  # ADR #525: each broker's own SNMP policy
    "routes/proxy_download.py",  # ADR #512: the proxy and its installers, public downloads
    "routes/mcp.py",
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

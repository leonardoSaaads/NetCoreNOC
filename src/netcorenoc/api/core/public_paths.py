"""The paths this appliance serves without resolving an identity (F41).

Split out of `declare.py` in v0.26.0 at the 400-line module guard, and re-exported there by
identity: `declare.UNAUTHENTICATED_PATHS` is still the name the route gate and every test read.
"""

from __future__ import annotations

__all__ = ["UNAUTHENTICATED_PATHS"]

# Every path this appliance serves **without resolving an identity** (F41). Membership here is the
# claim "no capability is required to fetch this", and it is the whole of that claim: a non-`/api`
# path that is not listed cannot be registered.
#
# Deliberately a literal set rather than an import from `routes_static`, which would be a circular
# import — `routes_static` registers through this module. The derivation is asserted instead of
# performed, by
# `tests/api/core/test_declaration.py::test_f41_the_allowlist_matches_what_is_actually_served`:
#
#     UNAUTHENTICATED_PATHS == {"/healthz", "/readyz", "/", OPENAPI}
#                              | {"/" + asset for asset in STATIC_ASSETS}
#
# so adding a static asset without listing it here fails, and listing one that is not served fails
# too. `/openapi.json` serves no schema since ADR #535 — only a 308 to `/api/openapi.json`, which
# asks for an identity (`web/apidoc.py`).
UNAUTHENTICATED_PATHS: frozenset[str] = frozenset(
    {
        "/healthz",  # liveness
        "/readyz",  # orchestrator readiness; ok/not-ok only, no detail
        # ADR #512: the proxy, its installers and its guide — code and documents, no secret, for a
        # customer's host that has no session (`web/proxy_download.py`).
        "/proxy/netcorenoc-proxy.pyz",
        "/proxy/SHA256SUMS",
        "/proxy/README.md",
        "/proxy/ca.pem",  # its own certificate, when it signed it itself (ADR #562)
        "/proxy/install.sh",
        "/proxy/install.ps1",
        "/proxy/netcorenoc-proxy.service",
        "/proxy/proxy.conf",
        "/proxy/Dockerfile",
        "/proxy/gnmic.yaml",  # gNMIc's configuration, with no address or secret in it (ADR #607)
        "/",  # the single-page UI
        "/openapi.json",  # a redirect to the schema, which asks for an identity (ADR #535)
        "/styles/core/tokens.css",
        "/styles/core/base.css",
        "/styles/core/shell.css",
        "/styles/core/charts.css",
        "/styles/core/components.css",
        "/styles/broker/situations.css",
        "/styles/broker/graph.css",
        "/styles/core/panels.css",
        "/styles/core/sign-in.css",
        "/styles/core/widths.css",
        "/styles/broker/health.css",
        "/styles/broker/maintenance.css",
        "/styles/broker/timeline.css",
        "/styles/broker/catalogue.css",
        "/styles/broker/overview.css",
        "/styles/broker/entities.css",
        "/styles/admin/availability.css",
        "/styles/admin/people.css",
        "/styles/broker/learning.css",
        "/styles/admin/settings.css",
        "/styles/admin/sso.css",
        "/styles/noc/plane.css",
        "/styles/noc/secrets.css",
        "/styles/noc/cases.css",
        "/styles/noc/evidence.css",  # ADR #595
        "/styles/noc/overview.css",
        "/styles/noc/routines.css",
        "/styles/noc/agents.css",
        "/styles/noc/customers.css",
        "/styles/noc/plugins.css",
        "/styles/noc/sla.css",
        "/styles/noc/circuits.css",
        "/styles/core/marks.css",
        "/styles/broker/first-run.css",
        "/styles/broker/learning-screens.css",
        "/styles/admin/audit.css",
        "/styles/noc/ollama.css",
        "/styles/broker/brokers.css",
        "/styles/broker/proxy.css",
        "/styles/broker/access.css",
        "/.well-known/security.txt",  # RFC 9116
        # v0.13.0: the console is an ES module graph (ADR #175). Every module is listed
        # individually, and that verbosity is the point: each line is the reviewable claim
        # "fetching this needs no capability". A glob here would make the claim unreadable
        # and would re-open F41 — an exemption that is accidentally true of the next path
        # somebody adds.
        "/app.js",
        "/app/core/api.js",
        "/app/widgets/destructive.js",
        "/app/core/dom.js",
        "/app/core/format.js",
        "/app/core/markdown.js",
        "/app/widgets/dialog.js",
        "/app/widgets/devicelog.js",
        "/app/widgets/mailwizard.js",
        "/app/signin/mssignin.js",
        # v0.16.6: the chart vocabulary and the arithmetic behind it (DECISIONS #305, #307).
        "/app/charts/charts.js",
        "/app/charts/compare.js",
        "/app/charts/chartdata.js",
        # v0.15.3: the drawn icon family (#236) and the shared password surface (V.2). Both are
        # fetched before any identity exists — the sign-in card imports them — so both are
        # unauthenticated by necessity as well as by claim.
        "/app/widgets/icons.js",
        "/app/shell/disclosure.js",
        "/app/shell/logo.js",
        "/app/signin/login.js",
        "/app/core/parameters.js",
        "/app/signin/password.js",
        "/app/core/registry.js",
        "/app/core/router.js",
        "/app/core/session.js",
        "/app/shell/shell.js",
        "/app/shell/sidebar.js",
        "/app/core/store.js",
        "/app/core/theme.js",
        "/app/core/updates.js",
        "/app/views/admin/account/account.js",
        "/app/views/admin/account/profile.js",
        "/app/views/admin/audit/audit.js",
        "/app/views/broker/network/classes.js",
        "/app/views/broker/network/entities.js",
        "/app/views/broker/network/graph.js",
        "/app/views/broker/learning/learning.js",
        "/app/views/broker/learning/learnuml.js",
        "/app/views/broker/overview/overview.js",
        "/app/views/broker/learning/promotion.js",
        "/app/views/broker/maintenance/maintenance.js",
        "/app/views/broker/network/quarantine.js",
        "/app/views/broker/learning/scorer.js",
        "/app/views/admin/settings/availroutes.js",
        "/app/views/admin/settings/networks.js",
        "/app/views/admin/settings/sections.js",
        "/app/views/admin/settings/settings.js",
        "/app/views/broker/situations/mergebox.js",
        "/app/views/broker/situations/situations.js",
        "/app/views/broker/network/timeline.js",
        # v0.15.3: the four modules under `views/` that were never views (#239).
        "/app/views/admin/settings/facts.js",
        "/app/views/broker/learning/model.js",
        "/app/views/admin/settings/retention.js",
        "/app/views/broker/situations/verdict.js",
        # v0.16.0: the operator gestures, their confidence control and the history list.
        "/app/views/broker/situations/lifecycle.js",
        "/app/views/broker/situations/restructure.js",
        "/app/views/broker/network/declare.js",
        "/app/views/broker/situations/members.js",
        "/app/views/broker/situations/why.js",
        # v0.16.1: the situation card, split out when the server-side search pushed
        # `views/broker/situations/situations.js` over the module-graph guard (DECISIONS #265).
        "/app/views/broker/situations/card.js",
        "/app/views/broker/overview/correlation.js",
        # v0.19.0: the Overview's model line. A static module like every other one — it resolves
        # no identity; the two routes it calls do.
        "/app/views/broker/overview/models.js",
        # v0.16.4: the judgement surface, split out when the state-dependent action surface pushed
        # `views/broker/situations/card.js` over the same guard (DECISIONS #291, #293).
        "/app/views/broker/situations/judge.js",
        "/app/views/broker/situations/bulkclear.js",
        "/app/views/broker/situations/decide.js",
        # v0.16.4: the controls that narrow the situation list — the count cards, the search box
        # and the tabs — split out when they became a block (DECISIONS #288, item 3, item 5).
        "/app/views/broker/situations/finder.js",
        # v0.16.6: the Overview's five chart bands (DECISIONS #304).
        "/app/views/broker/overview/pulse.js",
        # v0.16.7: the Overview's appliance half (DECISIONS #318).
        "/app/views/broker/overview/keeping.js",
        "/app/views/broker/overview/pipeline.js",
        # v0.16.7: active alarms by band, and what is on no band (DECISIONS #312).
        "/app/views/broker/overview/severity.js",
        # v0.21.0: the maintenance window. Four modules, on the seams Part IV draws — the
        # stepper, the per-target rule chips, the two time controls, and the marker every
        # role sees. Each is listed individually for F41's reason: a line here is the
        # reviewable claim "fetching this needs no capability", and a glob would make that
        # claim unreadable.
        "/app/views/broker/maintenance/mwform.js",
        "/app/views/broker/maintenance/mwdraft.js",
        "/app/views/broker/maintenance/mwrules.js",
        "/app/views/broker/maintenance/mwtime.js",
        "/app/views/broker/maintenance/mwmarker.js",
        "/app/views/broker/maintenance/mwsummary.js",
        "/app/views/broker/maintenance/mwreview.js",
        "/app/views/broker/maintenance/mwwhen.js",
        # v0.16.6: the Graph screen's second projection and its tables (DECISIONS #307, #310).
        # v0.16.6: the timeline's controls, column chart and summary (DECISIONS #311).
        "/app/views/broker/network/marks.js",
        # v0.16.6: evidence over time, and what cannot be drawn (DECISIONS #308).
        "/app/views/broker/learning/evidence.js",
        # v0.16.1: the console icon (F96). `img-src 'self'` forbids a data: URI.
        "/favicon.svg",
        # v0.16.4: the two disclosures in the top bar — the bell and the health control — split out
        # of `shell.js` (DECISIONS #288, #289).
        "/app/shell/notices.js",
        "/app/widgets/mentions.js",  # ADR #518
        "/app/shell/health.js",
        "/app/widgets/info.js",
        "/app/widgets/toggle.js",
        "/app/charts/layout.js",
        "/app/charts/netgraph.js",
        "/app/charts/otdr.js",
        "/app/charts/portchart.js",
        "/app/views/broker/network/element.js",
        "/app/views/broker/network/oidtree.js",
        "/app/views/broker/network/importbox.js",
        "/app/views/broker/maintenance/mwdetail.js",
        "/app/views/broker/maintenance/mwboard.js",
        "/app/charts/stack.js",
        "/app/views/broker/overview/sitsummary.js",
        "/app/views/broker/overview/topassets.js",
        "/app/views/broker/network/tlfilters.js",
        "/app/views/broker/situations/sequence.js",
        "/app/views/broker/network/nedetail.js",
        "/app/views/broker/network/reach.js",
        "/app/views/broker/network/cables.js",
        "/app/widgets/avatar.js",
        "/app/widgets/auditrows.js",
        "/app/views/admin/people/access.js",
        "/app/views/admin/people/capgrid.js",
        "/app/views/admin/people/people.js",
        "/app/views/admin/people/peoplelist.js",
        "/app/views/admin/people/custscope.js",
        "/app/views/admin/people/roles.js",
        "/app/views/admin/people/tokenspanel.js",
        "/app/views/admin/people/visibility.js",
        "/app/widgets/widgets.js",
        # v0.26.0 (ADR #414): the model's charts, Settings' Correlation, Autonomy and Search tabs,
        # and the Judge dashboard's two blocks.
        "/app/charts/modelcharts.js",
        "/app/views/broker/learning/decider.js",
        "/app/views/admin/settings/autonomy.js",
        "/app/views/broker/learning/searchpanel.js",
        "/app/views/broker/learning/sitejudge.js",
        # v0.27.0 (ADRs #423, #427): the league on the Judge screen.
        "/app/views/broker/learning/league.js",
        "/app/views/broker/learning/leaguecharts.js",
        "/app/views/broker/learning/leaguecompare.js",
        # v0.30.0 (ADRs #444-#446): recovery on the sign-in card — fetched before any identity
        # exists — a broker's SNMP, Config → Email, the API reference, the visibility examples, and
        # the sign-in artwork.
        "/app/signin/recover.js",
        # ADR #482: the sign-in's second step — the QR code, the code field, recovery codes. The
        # sign-in card imports it, so it is fetched before any identity exists.
        "/app/signin/twofactor.js",
        "/app/views/admin/settings/snmp.js",
        "/app/views/admin/settings/snmpuser.js",
        "/app/views/admin/settings/email.js",
        "/app/views/admin/settings/system.js",
        "/app/views/admin/settings/setrows.js",
        # ADR #540: Config → Availability, and each broker's Availability.
        "/app/views/admin/settings/availability.js",
        "/app/views/admin/settings/availrecords.js",
        "/app/views/admin/settings/availcluster.js",
        "/app/views/admin/settings/availfixes.js",
        "/app/views/admin/settings/availtopo.js",
        "/app/views/admin/settings/availdetail.js",
        "/app/views/broker/brokers/brokeravail.js",
        "/app/views/admin/people/apiref.js",
        "/app/views/admin/people/scopeexamples.js",
        # The NOC plane (ADRs #454-#458): the plane switch and the Secrets screen's modules.
        "/app/core/plane.js",
        "/app/views/noc/secrets/secrets.js",
        "/app/views/noc/secrets/secretform.js",
        "/app/signin/stepup.js",
        # ADR #570: single sign-on — the button, the window a confirmation runs in and the page it
        # ends on, the settings and an account's way in.
        "/app/signin/provider.js",
        "/app/signin/sso.js",
        "/app/views/admin/people/personsignin.js",
        "/app/views/admin/settings/sso.js",
        "/app/views/admin/settings/ssogroups.js",
        "/app/views/admin/settings/ssoguides.js",
        "/app/views/admin/settings/ssoscim.js",
        "/sso-done.html",
        "/sso-done.js",
        "/app/signin/codes.js",
        "/app/views/noc/secrets/secretdetail.js",
        "/app/views/noc/secrets/nocgrants.js",
        # Cases (ADRs #459-#461): the queue, the KPIs and one case's parts.
        "/app/views/noc/cases/cases.js",
        "/app/views/noc/files/attach.js",
        "/app/views/noc/files/casefiles.js",
        "/app/views/noc/files/fileplugin.js",
        "/app/views/noc/files/filetext.js",
        "/app/views/noc/files/fileviewer.js",
        "/app/views/noc/files/otdrpicture.js",
        "/app/views/noc/files/trace.js",
        "/app/views/noc/overview/nockpis.js",
        "/app/views/noc/cases/caseclock.js",
        "/app/views/noc/cases/caseform.js",
        "/app/views/noc/cases/caseacts.js",
        "/app/views/noc/cases/casefeed.js",
        "/app/views/noc/cases/caseemail.js",
        "/app/views/noc/cases/caseevidence.js",
        "/app/views/noc/cases/casedetail.js",
        "/app/views/noc/routines/routines.js",
        # ADR #468: the agents, the organization, the roster, a case's milestones and assignment.
        "/app/core/roster.js",
        "/app/views/noc/agents/agents.js",
        "/app/views/noc/agents/org.js",
        "/app/views/noc/overview/nocui.js",
        "/app/views/noc/agents/agentkey.js",
        "/app/views/noc/agents/agentform.js",
        "/app/views/noc/agents/agentcustomers.js",
        "/app/views/noc/agents/agentdetail.js",
        "/app/views/noc/agents/agentdash.js",
        "/app/views/noc/agents/agentruns.js",
        "/app/views/noc/agents/agentadmin.js",
        "/app/views/noc/cases/casemilestones.js",
        "/app/views/noc/cases/casereadings.js",
        "/app/views/noc/cases/caserun.js",
        "/app/views/noc/cases/caseassign.js",
        "/app/views/noc/cases/casetickets.js",  # ADR #584
        # ADR #470: the NOC's overview, the caller's NOC grants, the AI providers' marks.
        "/app/views/noc/overview/nocoverview.js",
        "/app/widgets/brands.js",
        "/app/widgets/copy.js",
        "/app/widgets/fold.js",
        "/app/views/noc/secrets/vaultui.js",
        "/app/views/noc/agents/aiproviders.js",
        "/app/views/noc/secrets/credlist.js",
        "/app/views/noc/customers/custaccess.js",
        "/app/views/noc/customers/custbrokers.js",
        "/app/views/noc/customers/custmail.js",
        # ADR #579: a customer's plugins.
        "/app/views/noc/plugins/plugin.js",
        "/app/views/noc/plugins/plugindoc.js",
        "/app/views/noc/plugins/pluginfields.js",
        "/app/views/noc/plugins/pluginform.js",
        "/app/views/noc/plugins/pluginimage.js",
        "/app/views/noc/plugins/pluginlog.js",
        "/app/views/noc/plugins/pluginstock.js",
        "/app/views/noc/plugins/pluginshelf.js",
        "/app/views/noc/plugins/plugintrust.js",
        "/app/views/noc/plugins/pluginui.js",
        "/app/views/noc/customers/custroutines.js",
        "/app/views/noc/customers/custrecords.js",
        "/app/views/noc/customers/custhead.js",
        "/app/views/noc/agents/agentrun.js",
        # ADR #477: what a local Ollama has, and moving an agent in the chart.
        "/app/views/noc/agents/ollamamodels.js",
        "/app/views/noc/agents/ollamahelp.js",
        "/app/views/noc/agents/orgmove.js",
        "/app/views/noc/agents/providers.js",
        # ADR #483: the Overview before the first trap.
        "/app/views/broker/overview/firstrun.js",
        "/app/views/noc/routines/routineform.js",
        "/app/views/noc/routines/routinekeep.js",
        "/app/views/noc/routines/routinemeasure.js",
        "/app/views/noc/routines/routineplugin.js",
        "/app/views/noc/routines/routinerun.js",
        "/app/views/noc/routines/routinetree.js",
        "/app/views/noc/routines/routinedoc.js",
        "/app/views/noc/overview/nocstart.js",
        "/app/views/admin/people/personsecurity.js",
        # ADR #473: the customers' books.
        "/app/views/noc/customers/customers.js",
        "/app/views/noc/customers/custbook.js",
        "/app/views/noc/customers/custcontacts.js",
        "/app/views/noc/customers/custdocs.js",
        "/app/views/noc/customers/circuits.js",
        "/app/views/noc/customers/circuitlive.js",
        "/app/views/noc/customers/circuitedit.js",
        # ADR #587: a customer's service level, a case's circuits, and what they share.
        "/app/views/noc/customers/sla.js",
        "/app/views/noc/customers/slaform.js",
        "/app/views/noc/customers/slareport.js",
        "/app/views/noc/customers/outageform.js",
        "/app/views/noc/cases/casecircuits.js",
        "/app/views/noc/cases/caseimpact.js",
        "/app/widgets/zones.js",
        "/app/core/files.js",
        "/app/core/live.js",
        # ADR #494: the brokers, and the work area's heading.
        "/app/core/brokers.js",
        "/app/shell/heading.js",
        "/app/views/broker/brokers/brokers.js",
        "/app/views/broker/brokers/brokerhome.js",
        "/app/views/broker/brokers/brokeraccess.js",
        "/app/views/broker/brokers/brokeraccessform.js",
        "/app/views/broker/brokers/brokeradmin.js",
        "/app/views/broker/brokers/brokersignals.js",
        "/app/views/broker/brokers/brokersyslog.js",
        "/app/views/broker/brokers/brokergnmi.js",
        "/app/views/broker/brokers/brokerwiring.js",
        "/app/views/broker/brokers/proxysetup.js",
        "/app/views/broker/brokers/brokerlearn.js",
        "/app/views/broker/brokers/brokerpick.js",
        "/app/views/broker/brokers/brokerwizard.js",
        "/app/views/broker/brokers/brokerready.js",
        "/app/views/broker/brokers/proxycommand.js",
        "/app/views/broker/brokers/proxypath.js",
        "/login-bg.svg",
        # Vendored third-party assets, pinned by CHECKSUMS.txt.
        "/vendor/htm-3.1.1.module.js",
        "/vendor/inter-5.3.0.latin.woff2",
        "/vendor/preact-10.29.8.module.js",
    }
)

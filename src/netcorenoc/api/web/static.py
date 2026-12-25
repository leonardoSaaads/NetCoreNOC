"""Public surface: liveness, readiness, the single-page UI, and its static assets.

No identity, no capability, no scope — which is why the declaration gate exempts non-``/api``
paths by consultation rather than by omission (`declare.require_declaration`). `STATIC_ASSETS` is
a compile-time allowlist, and `_asset_route` is the one registration in the package that is not a
decorator; `tests/api/core/test_declaration.py` pins both facts.
"""

from __future__ import annotations

import hashlib
from functools import cache
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse

import netcorenoc
from netcorenoc import __version__
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.web.compress import COMPRESSIBLE, VARY, accepts_gzip, gzip_etag, gzipped
from netcorenoc.api.web.stylesheets import STYLESHEETS
from netcorenoc.engine.operate.intake import SpoolFeed

# **Resolved from the PACKAGE, not by counting `.parent`s** (v0.16.2, DECISIONS #278).
#
# v0.7.2 wrote `Path(__file__).parent.parent / "ui"` when `api` became a package, and v0.16.2 moved
# this module one directory deeper into `api/routes/` — which silently repointed the console at
# `api/ui/`, a directory that does not exist. Every static route answered 500 and the console did
# not load at all. It was caught, but only because the behaviour record and eight UI tests drive
# the real server; nothing in the move itself could see it.
#
# A relative-parent count is a path written as a number, and it is wrong the moment the module
# moves. `netcorenoc.__file__` is the package's own location, so this is right from anywhere in
# the tree — the same reasoning `tests/support/paths.py` applies to the test suite.
UI_DIR = Path(netcorenoc.__file__).resolve().parent / "ui"
UI_FILE = UI_DIR / "index.html"

# v0.13.0: the console is an ES module graph, so every module has to be reachable. It is
# **enumerated**, not served from a directory (ADR #175).
#
# A directory route would be a path-traversal surface and — worse — it would make "what does this
# appliance serve?" unanswerable from the code. `STATIC_ASSETS` is a compile-time allowlist and
# `tests/api/core/test_declaration.py` pins that fact; turning it into a directory would delete a
# deny-by-default property to save typing.
#
# `tests/security/test_supply_chain.py::test_the_served_module_set_equals_the_module_set_on_disk`
# asserts the two sets are equal **in both directions**, so a module that exists and is not served,
# and a module that is served and does not exist, both fail.
_UI_MODULES = (
    "app.js",
    "app/core/api.js",
    "app/widgets/destructive.js",
    "app/core/dom.js",
    "app/core/format.js",
    "app/core/markdown.js",  # ADR #509
    "app/widgets/mailwizard.js",  # ADR #510
    "app/signin/mssignin.js",  # ADR #510
    # v0.16.6 (#305, #307): the chart types, and `chartdata.js`, their pure arithmetic (no DOM).
    "app/charts/charts.js",
    "app/charts/compare.js",
    "app/charts/chartdata.js",
    # v0.15.3: `icons.js` is the drawn icon family that replaces seventeen Unicode glyphs (#236);
    # `password.js` is the confirmation, length meter and reveal shared by the sign-in card and the
    # account screen, so the two cannot drift about what a valid password is (V.2).
    "app/widgets/icons.js",
    "app/shell/logo.js",
    "app/signin/login.js",
    "app/core/parameters.js",
    "app/signin/password.js",
    "app/core/registry.js",
    "app/core/router.js",
    "app/core/session.js",
    "app/shell/shell.js",
    "app/shell/sidebar.js",
    "app/core/store.js",
    "app/core/theme.js",
    "app/views/admin/account/account.js",
    "app/views/admin/account/profile.js",  # ADR #533: a person's profile, read-only
    "app/views/admin/audit/audit.js",
    "app/views/broker/network/classes.js",
    "app/views/broker/network/entities.js",
    "app/views/broker/network/graph.js",
    "app/views/broker/learning/learning.js",
    "app/views/broker/learning/learnuml.js",
    "app/views/broker/overview/overview.js",
    "app/views/broker/learning/promotion.js",
    "app/views/broker/maintenance/maintenance.js",
    "app/views/broker/network/quarantine.js",
    "app/views/broker/learning/scorer.js",
    "app/views/admin/settings/settings.js",
    "app/views/broker/situations/situations.js",
    "app/views/broker/network/timeline.js",
    # `views/parts/` — modules under `views/` that are NOT views. `registry.js` imports seventeen
    # screens; these four are imported by SIBLING views (`settings` takes facts and retention,
    # `scorer` takes model, `promotion` takes verdict). They lived beside the screens until
    # v0.15.3, when the import graph was read and the directory stopped saying something false
    # (DECISIONS #239). `model.js` and `verdict.js` arrived in v0.14.0 at the seam their screens
    # already had; `facts.js` and `retention.js` are the same shape, split out of `settings`.
    "app/views/admin/settings/facts.js",
    "app/views/broker/learning/model.js",
    "app/views/admin/settings/retention.js",
    "app/views/broker/situations/verdict.js",
    "app/views/broker/situations/lifecycle.js",
    # v0.20.0: the three restructuring gestures and their confidence, off `lifecycle.js` at the
    # module-graph ceiling — that file's own title said *"move, merge, split, name"*, and a name
    # is not a restructuring (DECISIONS #358).
    "app/views/broker/situations/restructure.js",
    "app/views/broker/network/declare.js",
    "app/views/broker/situations/members.js",
    "app/views/broker/situations/why.js",
    # v0.16.1: the situation card, split out when the server-side search pushed
    # `views/broker/situations/situations.js` over the module-graph guard (DECISIONS #265).
    "app/views/broker/situations/card.js",
    "app/views/broker/overview/correlation.js",
    # v0.16.4: the judgement surface, split out when the state-dependent action surface pushed
    # `views/broker/situations/card.js` over the same guard (DECISIONS #291, #293).
    "app/views/broker/situations/judge.js",
    "app/views/broker/situations/bulkclear.js",
    # v0.21.0: the maintenance window, on the seams Part IV draws. `mwform.js` is the
    # four-card stepper; `mwrules.js` the per-target chips that express D4; `mwtime.js` the
    # hand-written timeline bar and the city-to-zone combobox (hand-written because the DOM
    # harness cannot see d3 and cannot see whitespace); `mwmarker.js` the marker every role
    # sees on a device or a situation.
    "app/views/broker/maintenance/mwform.js",
    "app/views/broker/maintenance/mwdraft.js",
    "app/views/broker/maintenance/mwrules.js",
    "app/views/broker/maintenance/mwtime.js",
    "app/views/broker/maintenance/mwmarker.js",
    # v0.21.1: the Overview's planned-work card. It reads its own route and owns its own
    # failure, so a deployment that has withheld `mw.read` gets one quiet line on the
    # dashboard rather than five panels that never render.
    "app/views/broker/maintenance/mwsummary.js",
    # v0.21.1: card 4 of the stepper, split from `mwform.js` at the 400-line guard.
    "app/views/broker/maintenance/mwreview.js",
    # v0.29.0: card 2 of the stepper — zone, start and duration presets, patch band.
    "app/views/broker/maintenance/mwwhen.js",
    # v0.20.0: the decision bar — what may be pressed on a situation right now, and in what
    # words — off `judge.js`, which keeps when a press sends and what the server answered.
    "app/views/broker/situations/decide.js",
    # v0.16.4: the controls that narrow the situation list — the count cards, the search box
    # and the tabs — split out when they became a block (DECISIONS #288, item 3, item 5).
    "app/views/broker/situations/finder.js",
    # v0.16.6: the Overview's five chart bands, split out when they pushed
    # `views/broker/overview/overview.js` to
    # 22 552 bytes against the module graph's 17 579-byte ceiling (DECISIONS #304). The seam is
    # real: `overview.js` owns the screen's composition and its four states, `pulse.js` owns the
    # charts and the population each one may claim.
    "app/views/broker/overview/pulse.js",
    # v0.16.7: the Overview's appliance half, split from `pulse.js` when this release added a band
    # above it and the file had 484 bytes of headroom (DECISIONS #318). The seam is the subject:
    # `pulse.js` is about the network, this is about the appliance.
    "app/views/broker/overview/keeping.js",
    # ADRs #450, #451: the Overview's trap pipeline — the backlog, throughput in and out, decision
    # latency against the KPI and Zabbix's delay buckets — split from `keeping.js`, which kept the
    # host. The seam is the subject again: the work, and the machine it runs on.
    "app/views/broker/overview/pipeline.js",
    # v0.16.7: the band this release exists for — active alarms by severity, and the count
    # the appliance has NOT been able to place (DECISIONS #312).
    "app/views/broker/overview/severity.js",
    # v0.19.0: the Overview's model line — who is deciding, how far the operator's own judgements
    # are from training one, and the loss curve once a fit exists. One line and one bar on the
    # face of it; everything else behind a click.
    "app/views/broker/overview/models.js",
    # v0.16.6: the Graph screen's second projection and its two derived tables — everything on
    # that screen a test executes — split out of `views/broker/network/graph.js` at the same ceiling
    # (DECISIONS #307, #310).
    # v0.16.6: the timeline's hand-written half — the five controls, the column alternative to the
    # d3 scatter, and the per-element summary (DECISIONS #311). Same boundary as `estate.js`.
    "app/views/broker/network/marks.js",
    # v0.16.6: evidence over time, and the three things nothing measures (DECISIONS #308).
    "app/views/broker/learning/evidence.js",
    # v0.16.4: the top bar's bell and health control, split out of `shell.js` (DECISIONS #288-#289).
    "app/shell/notices.js",
    # ADR #518: mentions in a case's feed — the composer's `@`, the chips, the bell's list.
    "app/widgets/mentions.js",
    "app/shell/health.js",
    "app/widgets/info.js",
    "app/charts/layout.js",
    "app/charts/netgraph.js",
    "app/views/broker/network/element.js",
    "app/views/broker/network/oidtree.js",
    "app/views/broker/network/importbox.js",
    "app/views/broker/maintenance/mwdetail.js",
    "app/views/broker/maintenance/mwboard.js",  # ADR #503
    "app/charts/stack.js",
    "app/views/broker/overview/sitsummary.js",
    "app/views/broker/overview/topassets.js",
    "app/views/broker/network/tlfilters.js",
    "app/views/broker/situations/sequence.js",
    "app/views/broker/network/nedetail.js",
    "app/widgets/avatar.js",
    "app/views/admin/people/access.js",
    "app/views/admin/people/capgrid.js",
    "app/views/admin/people/people.js",
    "app/views/admin/people/peoplelist.js",  # ADR #513
    "app/views/admin/people/custscope.js",  # ADR #499: which customers a person serves
    "app/views/admin/people/roles.js",
    "app/views/admin/people/tokenspanel.js",
    "app/views/admin/people/visibility.js",
    "app/widgets/widgets.js",
    # v0.26.0 (ADR #414): the model's charts, Settings' Correlation, Autonomy and Search tabs, and
    # the Judge dashboard's two blocks.
    "app/charts/modelcharts.js",
    "app/views/broker/learning/decider.js",
    "app/views/admin/settings/autonomy.js",
    "app/views/broker/learning/searchpanel.js",
    "app/views/broker/learning/sitejudge.js",
    # v0.27.0 (ADRs #423, #427): the league on the Judge screen — the board, one model's ten
    # charts, and every model on shared axes. `shippedjudge.js` left with the single shipped model.
    "app/views/broker/learning/league.js",
    "app/views/broker/learning/leaguecharts.js",
    "app/views/broker/learning/leaguecompare.js",
    # v0.30.0: recovery on the sign-in card, Settings → SNMP and Email, the API reference and the
    # visibility examples (ADRs #444-#446).
    "app/signin/recover.js",
    # ADR #482: two-factor sign-in on screen (the QR code, the code field, recovery codes).
    "app/signin/twofactor.js",
    "app/views/admin/settings/snmp.js",
    "app/views/admin/settings/snmpuser.js",
    "app/views/admin/settings/email.js",
    "app/views/admin/settings/system.js",  # ADR #516
    "app/views/admin/settings/setrows.js",  # ADR #526
    "app/views/admin/settings/availability.js",  # ADR #540: System → Availability, a broker's own
    "app/views/admin/settings/availrecords.js",
    "app/views/admin/settings/availcluster.js",  # ADR #542: instances, hand-over, pod size
    "app/views/admin/settings/availfixes.js",  # ADR #556: each check's fix
    "app/views/admin/settings/availtopo.js",  # ADR #556: where it runs, drawn
    "app/views/admin/settings/availdetail.js",  # ADR #556: the details of what is picked
    "app/views/broker/brokers/brokeravail.js",
    "app/views/admin/people/apiref.js",
    "app/views/admin/people/scopeexamples.js",
    # The NOC plane (ADRs #454-#458): the top bar's Broker | NOC switch, the Secrets screen, and
    # the parts it composes — the credential form, the step-up, one credential, the custodians.
    "app/core/plane.js",
    "app/views/noc/secrets/secrets.js",
    "app/views/noc/secrets/secretform.js",
    "app/signin/stepup.js",  # ADR #511: shared by both planes
    "app/views/noc/secrets/secretdetail.js",
    "app/views/noc/secrets/nocgrants.js",
    # Cases (ADRs #459-#461): the queue, the KPIs, and one case's clocks, form, acts and feed.
    "app/views/noc/cases/cases.js",
    "app/views/noc/overview/nockpis.js",
    "app/views/noc/cases/caseclock.js",
    "app/views/noc/cases/caseform.js",
    "app/views/noc/cases/caseacts.js",
    "app/views/noc/cases/casefeed.js",
    "app/views/noc/cases/caseemail.js",  # ADR #500: email from the feed
    "app/views/noc/cases/casedetail.js",
    "app/views/noc/routines/routines.js",  # ADR #492: formerly playbooks.js
    # ADR #468: the NOC's agents and its organization (Paperclip's), the sidebar's roster, and a
    # case's milestones and assignment (Salesforce's record).
    "app/core/roster.js",
    "app/views/noc/agents/agents.js",
    "app/views/noc/agents/org.js",
    "app/views/noc/overview/nocui.js",
    "app/views/noc/agents/agentkey.js",
    "app/views/noc/agents/agentform.js",
    "app/views/noc/agents/agentcustomers.js",  # ADR #515
    "app/views/noc/agents/agentdetail.js",
    "app/views/noc/agents/agentdash.js",
    "app/views/noc/agents/agentruns.js",
    "app/views/noc/agents/agentadmin.js",
    "app/views/noc/cases/casemilestones.js",
    "app/views/noc/cases/caseassign.js",
    # ADR #470: the NOC's overview, what the caller holds in the NOC, and the AI providers' marks.
    "app/views/noc/overview/nocoverview.js",
    "app/widgets/brands.js",
    "app/views/noc/secrets/vaultui.js",
    "app/views/noc/agents/aiproviders.js",
    # ADR #481: a customer's Access and Email, and the credential list both they and the vault use.
    "app/views/noc/secrets/credlist.js",
    "app/views/noc/customers/custaccess.js",
    "app/views/noc/customers/custmail.js",
    "app/views/noc/customers/custroutines.js",  # ADR #501
    "app/views/noc/customers/custhead.js",  # ADR #507
    "app/views/noc/agents/agentrun.js",
    # ADRs #477, #550: what a local Ollama has or why none answered; moving an agent in the chart.
    "app/views/noc/agents/ollamamodels.js",
    "app/views/noc/agents/ollamahelp.js",
    "app/views/noc/agents/orgmove.js",
    # ADR #483: the Overview before the first trap — three pictures of what to do.
    "app/views/broker/overview/firstrun.js",
    "app/views/noc/routines/routineform.js",  # ADR #492: writing a routine
    "app/views/noc/routines/routinerun.js",  # ADR #533: a routine's contract, and a run asked for
    "app/views/noc/routines/routinedoc.js",  # ADR #533: the guided form's model, off routineform.js
    "app/views/noc/overview/nocstart.js",  # ADR #490: the NOC's three set-up panels
    "app/views/admin/people/personsecurity.js",  # ADR #490: a person's Security tab
    # ADR #473: the customers' books.
    "app/views/noc/customers/customers.js",
    "app/views/noc/customers/custbook.js",
    "app/views/noc/customers/custcontacts.js",
    "app/views/noc/customers/custdocs.js",
    "app/views/noc/customers/circuits.js",
    "app/views/noc/customers/circuitedit.js",
    # ADR #494: the brokers — their list, one broker's page and screens, adding one, choosing one;
    # and the work area's heading, which a broker's screens title.
    "app/core/brokers.js",
    "app/shell/heading.js",
    "app/views/broker/brokers/brokers.js",
    "app/views/broker/brokers/brokerhome.js",
    "app/views/broker/brokers/brokeradmin.js",  # ADR #511
    "app/views/broker/brokers/proxysetup.js",  # ADR #512
    "app/views/broker/brokers/brokerlearn.js",
    "app/views/broker/brokers/brokerpick.js",
    "app/views/broker/brokers/brokerwizard.js",
)

_VENDOR_ASSETS = (
    "vendor/preact-10.29.8.module.js",
    "vendor/htm-3.1.1.module.js",
)

STATIC_ASSETS = {
    **dict.fromkeys(_UI_MODULES, "application/javascript"),
    **dict.fromkeys(_VENDOR_ASSETS, "application/javascript"),
    **dict.fromkeys(STYLESHEETS, "text/css"),
    # v0.16.1 (F96): the console's own icon, served from this origin. Every page load asked for
    # `/favicon.ico` and got a 404 — trivial, and NOT trivially fixable, because the obvious
    # one-line repair is a `data:` URI in `index.html` and this appliance's CSP says
    # `img-src 'self'`. A browser fetches a favicon as an image, so that repair would have traded
    # a 404 for a silent CSP violation. An asset from this origin is what the policy permits.
    "favicon.svg": "image/svg+xml",
    # v0.30.0 (ADR #446): the sign-in artwork, self-hosted because `img-src 'self'`.
    "login-bg.svg": "image/svg+xml",
    # ADR #479: the console's typeface, self-hosted because the CSP allows `font-src 'self'` only.
    "vendor/inter-5.3.0.latin.woff2": "font/woff2",
    # RFC 9116 machine-readable security contact. Static, public, unauthenticated, additive to
    # this allowlist (not a new dynamic surface); it is served under the same CSP/security-headers
    # middleware and shipped in the package (ui/.well-known/security.txt).
    ".well-known/security.txt": "text/plain; charset=utf-8",
}


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the static routes on `app`."""
    store, engine, probes = ctx.store, ctx.engine, ctx.availability.probes
    route = DeclaredRoutes(app)

    # -- public routes -----------------------------------------------------------------

    @route.get("/healthz")
    async def healthz(request: Request) -> dict[str, str]:
        probes.saw(request)  # ADR #540: an outside monitor is calling
        return {"status": "ok", "version": __version__}

    @route.get("/readyz")
    async def readyz(request: Request, response: Response) -> dict[str, str]:
        """Orchestrator readiness (§A.5): 200 only when the DB is reachable, migrations are
        applied, and the trap spool accepts writes; 503 otherwise. Unauthenticated by design and so
        leaks no detail beyond ok/not-ok — the reasons live behind authenticated /api/stats.

        **A backlog is not unreadiness** (ADR #450). Before the spool, a nearly full queue made
        this answer 503, and so, briefly, did a trap past its deadline. An orchestrator that acts on
        readiness stops sending traffic, and for an appliance fed by UDP that means traps lost in
        front of it — the opposite of what a backlog needs. Being behind is a KPI, on the
        Overview and in the warnings; only a spool that refuses writes is a refusal of load. **Nor
        is a standby ready**, the database's or a stepping-down appliance (ADRs #540, #542).
        """
        probes.saw(request)
        ready = True
        try:
            async with store.reading():
                applied = await store.schema_version() == store.latest_schema_version()
                ready = applied and not await store.in_recovery() and not store.instance_lost
        except Exception:  # DB unreachable => not ready, never a 500
            ready = False
        feed = engine.feed
        if isinstance(feed, SpoolFeed) and feed.disk().get("error"):
            ready = False  # the spool refuses writes: accepted traps can no longer be kept
        if not ready:
            response.status_code = 503
            return {"status": "not ready"}
        return {"status": "ready"}

    # v0.23.0: every console file is `no-cache` — stored, but revalidated on each load against its
    # ETag, so an unchanged file costs a 304 and an upgraded one is fetched. Without it a browser
    # applied heuristic freshness to the modules and kept drawing the previous release's screens
    # after an upgrade (the report that v0.22.0 still showed the old severity glyphs).
    # The ETag is the file's content hash, so a 304 is exact; Starlette's FileResponse here does
    # not answer `If-None-Match`, which would make every revalidation a full download.
    # ADR #538: a module or a stylesheet goes gzipped to a browser that accepts it — never an API
    # answer (`compress.py` says why) — each representation with its own ETag.
    def _conditional(request: Request, path: Path, media_type: str) -> Response:
        tag = _content_etag(path)
        headers = {"Cache-Control": "no-cache", "ETag": tag}
        packed = None
        if media_type in COMPRESSIBLE:
            headers |= VARY
            if accepts_gzip(request.headers.get("accept-encoding", "")):
                packed = gzipped(path)
                headers |= {"ETag": gzip_etag(tag), "Content-Encoding": "gzip"}
        if request.headers.get("if-none-match") == headers["ETag"]:
            return Response(status_code=304, headers=headers)
        if packed is not None:
            return Response(packed, media_type=media_type, headers=headers)
        return FileResponse(path, media_type=media_type, headers=headers)

    @route.get("/", include_in_schema=False)
    async def index(request: Request) -> Response:
        return _conditional(request, UI_FILE, "text/html")

    def _asset_route(asset: str, media_type: str) -> None:
        async def serve(request: Request) -> Response:
            return _conditional(request, UI_DIR / asset, media_type)

        app.add_api_route(f"/{asset}", serve, include_in_schema=False)

    for _asset, _media in STATIC_ASSETS.items():
        _asset_route(_asset, _media)


@cache
def _content_etag(path: Path) -> str:
    """A strong validator from the file's bytes, computed once: shipped files do not change while
    the process runs, and a new release is a new process."""
    return '"' + hashlib.sha256(path.read_bytes()).hexdigest()[:32] + '"'

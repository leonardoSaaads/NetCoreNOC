"""`create_app` — build the perimeter, build the context, register the routes. Nothing else.

The middleware order and the perimeter's step sequence are described once, in
`docs/architecture/DESIGN.md` § "v0.7.2 — the perimeter as a named component". They used to be a
paragraph at the top of a 1 752-line `api.py`; they are not restated here, because one description
is easier to keep true than two.

Two things in this file are load-bearing rather than cosmetic:

* **The `register()` calls run in the order the routes were declared at v0.7.1.** FastAPI resolves
  the first matching route, so `/api/situations` before `/api/situations/{sid}` and
  `/api/scorer/preview` before the bare `POST /api/scorer` decide which handler answers.
  `tests/repo/test_architecture.py::test_route_table_order_is_unchanged` pins the whole 48-entry
  table.
* **The perimeter's methods are aliased to the names the handlers already call them by**, and each
  route module rebinds them again at the top of its `register()`. That is what let 1 752 lines
  become sixteen modules with every handler body textually unchanged (DECISIONS #78).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, cast

from fastapi import Depends, FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from netcorenoc import __version__
from netcorenoc.api import (
    access,
    agents,
    brokers,
    cases,
    customers,
    learning,
    network,
    noc,
    settings,
    situations,
    web,
)
from netcorenoc.api.core import broker_view, declare
from netcorenoc.api.core.body_limit import BodyLimit
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.perimeter import (
    PREVIEW_RATE_CAPACITY,
    PREVIEW_RATE_REFILL,
    RATE_CAPACITY,
    RATE_REFILL,
    SECURITY_HEADERS,
    Perimeter,
    RateLimiter,
)
from netcorenoc.crosscutting.identity.throttle import LoginThrottle
from netcorenoc.crosscutting.sso.scim import ScimError
from netcorenoc.engine.noc import circuitlive
from netcorenoc.engine.operate.availability import Availability
from netcorenoc.engine.operate.pods import Pods
from netcorenoc.engine.watch.ports import Ports
from netcorenoc.engine.watch.reader import Reader
from netcorenoc.engine.watch.silence import Watch
from netcorenoc.engine.watch.wiring import Wiring
from netcorenoc.ingest.vocabulary import trappack
from netcorenoc.store import STORAGE_ERRORS, OutOfRangeError

if TYPE_CHECKING:
    from netcorenoc.crosscutting.process.runtime import RuntimeConfig
    from netcorenoc.main import Engine

log = logging.getLogger("netcorenoc")


async def _invalid_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """A 422 that names what was wrong and never repeats it (ADR #453).

    FastAPI's own answer echoes each offending value as ``input`` — for a sign-in, a password
    change or a reset, the password itself, into the response and any log or proxy that keeps
    response bodies. Where and why is enough to fix a request."""
    errors = [{k: e[k] for k in ("type", "loc", "msg") if k in e} for e in exc.errors()]
    for error in errors:  # a validator's own sentence, without pydantic's "Value error, " in front
        if isinstance(error.get("msg"), str):
            error["msg"] = error["msg"].removeprefix("Value error, ")
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})


async def _out_of_range(_request: Request, _exc: OutOfRangeError) -> JSONResponse:
    """An id or a number past what its column holds names nothing that exists (ADR #493): a 422
    like any other unusable request, where it used to be a 500 and a traceback in the log."""
    return JSONResponse(
        status_code=422, content={"detail": "a number in the request is out of range"}
    )


async def _database_away(request: Request, exc: Exception) -> JSONResponse:
    """ADR #543: the database failing over under a request — CloudNativePG moving its primary, a
    restart — answers 503 and when to try again, not a 500 and a traceback per request: the lab
    logged one for each console poll during the seconds of a switch. The store reconnects alone."""
    log.warning(
        "%s %s: the database is unavailable (%s)",
        request.method,
        request.url.path,
        type(exc).__name__,
    )
    headers = {**SECURITY_HEADERS, "Cache-Control": "no-store", "Retry-After": "5"}
    detail = "the database is unavailable for a moment; try again"
    return JSONResponse(status_code=503, content={"detail": detail}, headers=headers)


async def _server_error(_request: Request, _exc: Exception) -> JSONResponse:
    """An unhandled error, answered with nothing about it. This response leaves through the
    outermost middleware, which the perimeter's header middleware does not wrap, so it carries
    the same headers itself; the server still logs the traceback (Starlette re-raises)."""
    headers = {**SECURITY_HEADERS, "Cache-Control": "no-store"}
    return JSONResponse(status_code=500, content={"detail": "internal error"}, headers=headers)


def create_app(
    engine: Engine,
    extra_stats: Callable[[], dict[str, Any]] | None = None,
    rate_capacity: float = RATE_CAPACITY,
    rate_refill: float = RATE_REFILL,
    throttle: LoginThrottle | None = None,
    tls_enabled: bool = False,
    runtime: RuntimeConfig | None = None,
    warnings: Callable[[], list[str]] | None = None,
    preview_rate_capacity: float = PREVIEW_RATE_CAPACITY,
    preview_rate_refill: float = PREVIEW_RATE_REFILL,
    availability: Availability | None = None,
    pods: Pods | None = None,
    watch: Watch | None = None,
    reader: Reader | None = None,
    wiring: Wiring | None = None,
    ports: Ports | None = None,
) -> FastAPI:
    # ADR #535: no route of FastAPI's own. The schema is served at `/api/openapi.json`, which asks
    # for an identity, and `/openapi.json` redirects there (`web/apidoc.py`).
    app = FastAPI(
        title="NetCoreNOC", version=__version__, docs_url=None, redoc_url=None, openapi_url=None
    )
    app.state.stopping = asyncio.Event()  # set by `QuietServer.stop`: the live streams end
    # v0.24.0 (ADR #400): read the built-in trap pack now, so the first screen that resolves a
    # class does not pay for decompressing it. Cached: every later call is free.
    trappack.pack()
    preview_limiter = RateLimiter(preview_rate_capacity, preview_rate_refill)
    throttle = throttle or LoginThrottle()
    store = engine.store

    # The whole HTTP security boundary, built once.
    perimeter = Perimeter(
        store, rate_capacity=rate_capacity, rate_refill=rate_refill, warnings=warnings
    )
    # v0.28.0: no route reads a body over 1 MiB. Added before the perimeter's middleware so the
    # perimeter wraps it and a 413 carries the same security headers as every other response.
    app.add_middleware(BodyLimit)
    app.middleware("http")(perimeter.security_headers)
    app.add_exception_handler(RequestValidationError, _invalid_request)  # type: ignore[arg-type]
    app.add_exception_handler(OutOfRangeError, _out_of_range)  # type: ignore[arg-type]
    app.add_exception_handler(ScimError, access.scim.refused)  # type: ignore[arg-type]
    for away in STORAGE_ERRORS:
        app.add_exception_handler(away, _database_away)
    app.add_exception_handler(Exception, _server_error)

    # Everything the route modules need, resolved once. Each `register()` rebinds the fields it
    # uses to local names as its first statement, which is what keeps every handler body
    # textually identical to v0.7.1 (DECISIONS #78).
    reader = reader or Reader(store)
    ctx = AppContext(
        engine=engine,
        store=store,
        perimeter=perimeter,
        security=perimeter.security,
        guarded=[Depends(perimeter.security)],
        scope_for=perimeter.scope_for,
        broker_scope=broker_view.broker_scope(store, perimeter.scope_for),
        all_warnings=perimeter.all_warnings,
        write_txn=perimeter.write_txn,
        governance=perimeter.governance,
        preview_limiter=preview_limiter,
        throttle=throttle,
        extra_stats=extra_stats,
        runtime=runtime,
        tls_enabled=tls_enabled,
        availability=availability or Availability(engine),
        pods=pods or Pods(store, None),
        watch=watch or Watch(store, lambda alarm: engine.queue.put(alarm)),
        reader=reader,
        wiring=wiring or Wiring(store, reader),
        ports=ports
        or Ports(store, reader, lambda a: engine.queue.put(a), lambda: circuitlive.wanted(store)),
        lend=brokers.lending.Lending(store, reader).read,
    )

    # Registration order is v0.7.1's declaration order, and it is behaviour: see the module
    # docstring. Do not sort these.
    web.apidoc.redirect_schema(app)  # where FastAPI registered its schema route: first
    web.static.register(app, ctx)
    access.auth.register(app, ctx)
    access.two_factor.register(app, ctx)  # ADR #482: the sign-in's second step, beside the first
    situations.read.register(app, ctx)
    # v0.16.0: the five operator gestures, split across two modules on whether they assert
    # anything about a grouping — the distinction `PREREGISTRATION-0.16.0.md` §1 turns into a
    # prohibition, expressed in the module tree rather than only in a docstring.
    #
    # **Registered before `situations/operate.py`**, and the reason is the behaviour record rather
    # than the router: `tests/support/behaviour_identity.py` drives every route in registration
    # order against one database, so a `close` driven first leaves every gesture after it answering
    # 409 on a resolved situation. That is a true response and a weak pin — it would not catch a
    # regression in any of the three handlers. Ordering is free here (every path is a distinct
    # literal and none can shadow another), so it is chosen to make the record say more.
    situations.lifecycle.register(app, ctx)
    situations.proposals.register(app, ctx)  # v0.27.0: an operator's answer to a pending proposal
    situations.related.register(app, ctx)  # ADR #489: the merge picker's ranked candidates
    situations.annotate.register(app, ctx)
    situations.operate.register(app, ctx)
    access.users.register(app, ctx)  # ADR #453: the accounts, split from `admin`, same order
    access.admin.register(app, ctx)
    access.people.register(app, ctx)  # v0.25.0: names and photos, after the accounts they belong to
    learning.scorer.register(app, ctx)
    learning.promotion.register(app, ctx)
    learning.models.register(app, ctx)
    learning.decider.register(app, ctx)  # v0.26.0: what decides, autonomy, the search, the judge
    access.governance.register(app, ctx)
    access.audit.register(app, ctx)
    # v0.21.0. **`maintenance` before `inventory`**, and it is behaviour rather than taste:
    # `tests/support/behaviour_identity.py` drives every route in registration order against one
    # database, and a window created before the organizations are listed makes the listing's
    # `ne_count` say something. Registered after `audit` so the audit rows a window write
    # produces are already in the record the audit routes read.
    # **`maintenance_ops` before `maintenance`**, and it is behaviour: FastAPI resolves the
    # first matching route, so `POST /api/maintenance-windows/preview` has to be declared
    # before `POST /api/maintenance-windows/{wid}` or it is read as a window whose id is
    # the literal string `preview`.
    network.maintenance_ops.register(app, ctx)
    network.maintenance.register(app, ctx)
    network.inventory.register(app, ctx)
    network.host.register(app, ctx)
    network.activity.register(app, ctx)
    network.elements.register(app, ctx)
    network.cables.register(app, ctx)  # ADR #608: a cable written by hand
    cases.attention.register(app, ctx)
    network.catalogue.register(app, ctx)
    situations.events.register(app, ctx)
    # v0.30.0: the receiver's SNMP policy (#444), outgoing email and recovery by email (#445).
    # Appended, so every earlier route keeps its place in the table.
    settings.snmp.register(app, ctx)
    settings.email.register(app, ctx)
    settings.mail_signin.register(app, ctx)  # ADR #510: a mailbox signed in with Microsoft
    access.recovery.register(app, ctx)
    web.apidoc.register(app, ctx)
    # The NOC plane (ADRs #454-#461), appended for the same reason: the vault, then who may hold
    # it, then cases (`/kpis` before `/{sid}`, which would read it as a case id) and their feed.
    noc.secrets.register(app, ctx)
    noc.noc_access.register(app, ctx)
    noc.providers.register(app, ctx)  # ADR #471
    cases.cases.register(app, ctx)
    noc.noc_overview.register(app, ctx)  # ADR #470
    cases.case_feed.register(app, ctx)
    cases.case_files.register(app, ctx)  # ADRs #594, #595, #602: a case's files and readings
    cases.case_signals.register(app, ctx)  # ADR #606: what its devices logged
    cases.case_attach.register(app, ctx)  # ADR #602: a person attaches one, or takes it out
    cases.case_email.register(app, ctx)  # ADR #500: email from the case's feed
    customers.customer_mailbox.register(app, ctx)  # ADR #510: a customer's mailbox, in steps
    noc.noc_exec.register(app, ctx)  # ADR #462: the executor
    # ADR #533: `…/playbooks/guide` and `…/check` before `…/{playbook_id}`, which would read them
    # as ids; a run asked for is with them.
    cases.routine_tools.register(app, ctx)
    cases.playbooks.register(app, ctx)  # ADR #463
    # ADRs #465-#467: the agents (`/me` before `/{agent_id}`, in the module), case routing.
    agents.agents.register(app, ctx)
    cases.case_agents.register(app, ctx)
    # ADR #473: the customers' books — instructions, memory, workbook, documents, circuits.
    customers.customers.register(app, ctx)
    customers.customer_docs.register(app, ctx)
    customers.agent_release.register(app, ctx)  # ADR #515: what a customer's agents may read
    customers.circuit_live.register(app, ctx)  # ADR #614: before `/circuits/{circuit_id}`
    customers.circuits.register(app, ctx)
    customers.customer_brokers.register(app, ctx)  # ADR #613: reading through its brokers
    customers.sla.register(app, ctx)  # ADR #587
    customers.records.register(app, ctx)  # ADR #611
    customers.customer_mail.register(app, ctx)  # ADR #481: each customer's email
    customers.customer_plugins.register(app, ctx)  # ADR #579: each customer's plugins
    customers.plugin_runs.register(app, ctx)  # ADR #581: read, trusted, tried
    cases.case_plugins.register(app, ctx)  # ADR #583: and their use on a case
    cases.case_tickets.register(app, ctx)  # ADR #584: and the case's ticket there
    # ADR #494: the brokers. The proxy's door first: `POST /api/brokers/{broker_id}` would read
    # `ingest` as a broker id.
    brokers.broker_ingest.register(app, ctx)
    brokers.broker_gnmi.register(app, ctx)  # ADR #612: the gNMI collector's door, and its token
    brokers.brokers.register(app, ctx)
    brokers.broker_admin.register(app, ctx)  # ADR #511: its step-up acts
    brokers.broker_snmp.register(app, ctx)  # ADR #525: its own SNMP policy
    brokers.broker_signals.register(app, ctx)  # ADRs #605, #606: silence, syslog
    brokers.broker_syslog.register(app, ctx)
    brokers.broker_access.register(app, ctx)  # ADRs #612, #613: its own access, and the share
    web.proxy_download.register(app, ctx)  # ADR #512: the proxy, from the server it talks to
    # ADR #540: availability — the checks, thresholds, records, a broker's silence, metrics.
    settings.availability.register(app, ctx)
    settings.metrics.register(app, ctx)
    # ADRs #570-#574: the identity provider — signing in through it, the settings that trust it,
    # moving an account to it, and the people and groups it provisions.
    access.sso.register(app, ctx)
    settings.sso.register(app, ctx)
    access.sign_in_way.register(app, ctx)
    access.scim.register(app, ctx)
    agents.mcp_endpoint.register(app, ctx)  # ADR #466: the MCP endpoint, last — it calls the others

    # F40: the gate's completeness half. `DeclaredRoutes` refuses at registration and gives the
    # better error; this re-checks the *result*, so a route registered by any other path — an
    # unwrapped verb, a direct registration on the app, something not yet written — cannot reach a
    # running process undeclared. Before returning, deliberately: a mis-declared route must stop
    # startup, not fail only under test.
    declare.assert_every_route_is_declared(app)
    return app


class _RoutesOnly:
    """What `create_app` is given when only its routes are wanted: building the application reads
    neither the engine nor its store — only a request would, and none is served."""

    store = None


def openapi_document() -> dict[str, Any]:
    """The schema `/api/openapi.json` serves, built with no database and no network: what
    `netcorenoc openapi` writes for a code generator that holds no token (ADR #535)."""
    return create_app(cast("Engine", _RoutesOnly())).openapi()

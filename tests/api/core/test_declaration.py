"""The route-declaration discipline (v0.7.2, Workstream 3).

F34 existed because a route's **scope posture** was expressed nowhere at all: three editor write
routes simply did not have one, and no table, no test and no reviewer could notice the omission.
`rbac.ROUTE_SCOPE` is that missing declaration, and these tests are what make it worth having:

* an undeclared route cannot be registered — the failure happens while the application is being
  built, so an appliance carrying one does not start;
* the gate is the **only** registration path, so it cannot be bypassed by a contributor in a hurry;
* both declaration tables are complete against the **live app object**, so they cannot drift;
* and every declared posture is checked against the route's **observed behaviour**, which is what
  makes the table a fact about the code rather than a comment on it (DECISIONS #80).
"""

from __future__ import annotations

import asyncio
import contextlib
import inspect
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import APIRouter, FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.routing import Route

from netcorenoc.api.app import create_app
from netcorenoc.api.core import declare
from netcorenoc.api.core.declare import DeclaredRoutes, UndeclaredRouteError, require_declaration
from netcorenoc.api.web import proxy_download as routes_proxy
from netcorenoc.api.web import static as routes_static
from netcorenoc.crosscutting import rbac
from netcorenoc.crosscutting.identity import auth
from netcorenoc.crosscutting.rbac import account_map as _account_map
from netcorenoc.crosscutting.rbac import noc_map as _noc_map
from netcorenoc.crosscutting.rbac import route_map as _route_map  # noqa: F401  (rbac.route_map)
from netcorenoc.crosscutting.rbac import settings_map as _settings_map
from netcorenoc.engine.noc import casefiles
from netcorenoc.store import Store
from scopeutil import NARROW, activate_scope
from sor import sor

import authutil
import paths
import util

PKG = paths.REPO_ROOT / "src" / "netcorenoc" / "api"
_RAW_DECORATORS = ("@app.get(", "@app.post(", "@app.delete(", "@app.put(", "@app.patch(")
BASE = 1_700_000_000.0


# --- the gate itself ---------------------------------------------------------------------


def test_an_undeclared_api_route_cannot_be_registered() -> None:
    """The headline guarantee: registration raises, so the process never starts with it."""
    route = DeclaredRoutes(FastAPI())
    with pytest.raises(UndeclaredRouteError) as excinfo:

        @route.get("/api/undeclared")
        async def _handler() -> dict[str, str]:  # pragma: no cover - never registered
            return {}

    message = str(excinfo.value)
    assert "GET /api/undeclared" in message
    assert "rbac.ROUTE_PERMISSIONS" in message and "rbac.ROUTE_SCOPE" in message


def test_a_route_declared_only_in_route_permissions_is_still_refused() -> None:
    """Half a declaration is not a declaration. The message names the table that is missing."""
    route = DeclaredRoutes(FastAPI())
    key = ("GET", "/api/half-declared")
    rbac.ROUTE_PERMISSIONS[key] = "stats.read"
    try:
        with pytest.raises(UndeclaredRouteError) as excinfo:

            @route.get("/api/half-declared")
            async def _handler() -> dict[str, str]:  # pragma: no cover - never registered
                return {}

        assert "rbac.ROUTE_SCOPE" in str(excinfo.value)
        assert "rbac.ROUTE_PERMISSIONS" not in str(excinfo.value)
    finally:
        del rbac.ROUTE_PERMISSIONS[key]


def test_public_and_non_api_routes_are_exempt_by_consultation() -> None:
    """`POST /api/login` is exempt because `PUBLIC_ROUTES` says so, not because both tables
    happen to omit it — and `/healthz`-class paths are exempt because they carry no identity."""
    assert ("POST", "/api/login") in rbac.PUBLIC_ROUTES
    assert ("POST", "/api/login") not in rbac.ROUTE_PERMISSIONS
    assert ("POST", "/api/login") not in rbac.ROUTE_SCOPE
    route = DeclaredRoutes(FastAPI())

    @route.post("/api/login")
    async def _login() -> dict[str, str]:  # pragma: no cover - not called
        return {}

    @route.get("/healthz")
    async def _healthz() -> dict[str, str]:  # pragma: no cover - not called
        return {}


def test_the_gate_is_the_only_registration_path() -> None:
    """No raw `@app.<verb>` decorator anywhere under `netcorenoc/api/`.

    The discipline is only a discipline if there is no way round it. `add_api_route` is the one
    remaining non-decorator registration and it is confined to `web/static.py`, where it serves
    a compile-time allowlist of non-`/api` files — see the test below.
    """
    offenders = [
        f"{path.name}:{n}: {line.strip()}"
        for path in sorted(PKG.rglob("*.py"))
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)
        if line.lstrip().startswith(_RAW_DECORATORS)
    ]
    assert not offenders, (
        "routes must be registered through DeclaredRoutes, never on the FastAPI app directly:\n  "
        + "\n  ".join(offenders)
    )


def test_add_route_is_confined_to_the_schema_redirect() -> None:
    """ADR #535: Starlette's `add_route` registers outside `DeclaredRoutes` too, so its one caller
    is named — `/openapi.json`'s redirect, in the shape FastAPI's own schema route had — and the
    path it registers is one `UNAUTHENTICATED_PATHS` lists."""
    sources = {path.name: path.read_text(encoding="utf-8") for path in PKG.rglob("*.py")}
    users = sorted(name for name, text in sources.items() if ".add_route(" in text)
    assert users == ["apidoc.py"], f"add_route must have exactly one caller, found {users}"
    assert 'add_route("/openapi.json"' in sources["apidoc.py"]
    assert "/openapi.json" in declare.UNAUTHENTICATED_PATHS


def test_add_api_route_is_confined_to_the_static_asset_allowlist() -> None:
    """The one registration that is not a decorator, named rather than left to be found.

    `_asset_route` registers the four entries of `STATIC_ASSETS` — a compile-time allowlist of
    non-`/api` files served with no identity and no capability. It is outside the declaration gate
    by design (there is nothing for a static file to declare), and it must stay the only one.
    """
    sources = {path.name: path.read_text(encoding="utf-8") for path in PKG.rglob("*.py")}
    users = sorted(name for name, text in sources.items() if "add_api_route" in text)
    assert len(users) == 1, f"add_api_route must have exactly one caller, found {users}"
    assert "STATIC_ASSETS" in sources[users[0]], (
        f"add_api_route lives in {users[0]}, which does not own the static-asset allowlist"
    )


# --- v0.7.4: F40, the gate is complete for every registration path -----------------------


async def _create_app_with(store: Store, sabotage: Any) -> object:
    """Build a real app through `create_app`, with `sabotage(app)` run during registration.

    The extra route is added from inside `situations/events.py::register` — the last `register()`
    call — so it is present on the application *before* `create_app` returns, which is the only way
    to test that the post-hoc assertion fires where it is claimed to fire rather than in a test.
    """
    from netcorenoc.api.situations import events as routes_events

    original = routes_events.register

    def patched(app: Any, ctx: Any) -> None:
        original(app, ctx)
        sabotage(app)

    routes_events.register = patched
    try:
        return (await authutil.make_env(store))[2]
    finally:
        routes_events.register = original


async def _handler() -> dict[str, str]:  # pragma: no cover - never actually served
    return {}


async def test_f40_a_route_registered_without_the_decorator_fails_create_app(store: Store) -> None:
    """**F40.** The hole: `DeclaredRoutes` wraps three verbs and only the decorator form, so a
    route registered directly on the FastAPI application reached the route table without ever
    consulting the gate — reproduced by execution in `docs/gates/v0.7.4-phase-0.md` §2.

    The fix is a post-hoc assertion over the built app, so it does not matter *how* the route got
    there. `create_app` must refuse to return.
    """
    with pytest.raises(UndeclaredRouteError) as excinfo:
        await _create_app_with(
            store,
            lambda app: app.add_api_route("/api/undeclared-bypass", _handler, methods=["GET"]),
        )
    assert "GET /api/undeclared-bypass" in str(excinfo.value)
    assert "rbac.ROUTE_PERMISSIONS" in str(excinfo.value)


@pytest.mark.parametrize("verb", ["put", "patch"])
async def test_f40_a_route_registered_by_an_unwrapped_verb_fails_create_app(
    store: Store, verb: str
) -> None:
    """**F40, the second uncovered path.** `DeclaredRoutes` has no `put` and no `patch`, so those
    verbs could only be registered on the app directly — and were therefore ungated.

    The post-hoc assertion covers them without anyone having enumerated them, which is the
    property that makes it complete by construction rather than by list: nothing in
    `assert_every_route_is_declared` mentions a verb.
    """
    path = f"/api/undeclared-{verb}"
    with pytest.raises(UndeclaredRouteError) as excinfo:
        await _create_app_with(store, lambda app: getattr(app, verb)(path)(_handler))
    assert f"{verb.upper()} {path}" in str(excinfo.value)


async def test_f40_the_assertion_runs_before_create_app_returns(store: Store) -> None:
    """It must stop the process, not fail only under test.

    A guard that runs in CI but not at startup is a guard an operator can ship past. `create_app`
    calls it as its last statement, so an appliance carrying an undeclared route does not start —
    the same class of guarantee as the capability ceiling.
    """
    source = inspect.getsource(create_app)
    assert "assert_every_route_is_declared(app)" in source
    body = source.split("assert_every_route_is_declared(app)", 1)[1]
    assert body.strip() == "return app", (
        "the declaration assertion must be the last thing create_app does before returning; "
        f"found {body.strip()!r} after it"
    )


def test_f40_the_decorator_time_refusal_is_kept_as_well() -> None:
    """The gate got a second check, not a replacement (build prompt directive 4).

    Failing at the point of registration names the route the contributor just wrote; failing at
    the end of `create_app` names it too but three hundred lines away. Both, therefore.
    """
    route = DeclaredRoutes(FastAPI())
    with pytest.raises(UndeclaredRouteError):
        route.get("/api/still-refused-at-registration")


# --- v0.7.4: F41, the exemption is an allowlist, not a path prefix -----------------------


@pytest.mark.parametrize("path", ["/metrics", "/admin/debug", "/status", "/vendor/other.js"])
def test_f41_a_non_api_path_outside_the_allowlist_is_refused(path: str) -> None:
    """**F41.** Before v0.7.4 `require_declaration` returned early for anything not under `/api`,
    so `/metrics` — already on the ROADMAP — would have been exempt **by accident**.

    Reproduced on the unmodified tree in `docs/gates/v0.7.4-phase-0.md` §2: all of these returned
    without raising.
    """
    with pytest.raises(UndeclaredRouteError) as excinfo:
        require_declaration("GET", path)
    assert "UNAUTHENTICATED_PATHS" in str(excinfo.value)


# The public surface, derived from what `web/static.py` serves plus the health endpoints and
# FastAPI's schema route — deliberately **not** from `declare.UNAUTHENTICATED_PATHS`. Parametrising
# over the allowlist would make the test vacuous if the allowlist were ever emptied, and it would
# also make this file uncollectable against a tree that predates the constant, which is how the
# fail-on-the-unmodified-tree proof is taken (`docs/gates/v0.7.4-phase-2.md` §3).
PUBLIC_SURFACE = sorted(
    {"/healthz", "/readyz", "/", "/openapi.json"}
    | {f"/{asset}" for asset in routes_static.STATIC_ASSETS}
    | {f"/proxy/{name}" for name in routes_proxy.DOWNLOADS}  # ADR #512
)


@pytest.mark.parametrize("path", PUBLIC_SURFACE)
def test_f41_every_currently_served_public_path_is_still_accepted(path: str) -> None:
    """The gate got stronger, never narrower (build prompt §4.3).

    Every path the appliance serves without an identity must still pass. If this fails, the fix
    removed a public route rather than closing a hole — a build failure, not a test to update.

    This one passes on the unmodified tree too, and that is the point: it is the direction the fix
    must **not** change.
    """
    require_declaration("GET", path)


def test_f41_the_allowlist_matches_what_is_actually_served() -> None:
    """The allowlist is *asserted against* `web/static.py`, so the two cannot diverge.

    `declare.py` cannot import `web/static.py` — that module registers through this one, and the
    import would be circular — so the derivation is checked here instead of performed there. Adding
    a static asset without listing it fails; listing a path that is not served fails too.
    """
    derived = (
        {"/healthz", "/readyz", "/", "/openapi.json"}
        | {f"/proxy/{name}" for name in routes_proxy.DOWNLOADS}
        | {f"/{asset}" for asset in routes_static.STATIC_ASSETS}
    )
    assert set(declare.UNAUTHENTICATED_PATHS) == derived, (
        "declare.UNAUTHENTICATED_PATHS has drifted from what routes_static.py registers:\n"
        f"  only in the allowlist: {sorted(set(declare.UNAUTHENTICATED_PATHS) - derived)}\n"
        f"  only served:           {sorted(derived - set(declare.UNAUTHENTICATED_PATHS))}"
    )


async def test_f41_the_allowlist_is_exactly_the_live_non_api_surface(store: Store) -> None:
    """The other direction, against the **built app** rather than against the source.

    `test_f41_the_allowlist_matches_what_is_actually_served` checks the allowlist against the
    module that registers the assets. This checks it against the routes that actually exist —
    including `/openapi.json`, which FastAPI registered itself until ADR #535 and which is now a
    redirect `web/apidoc.py` registers in the same place and shape.
    """
    _engine, _queue, app = await authutil.make_env(store)
    live = {path for _method, path in _live_routes(app) if not path.startswith("/api")}
    assert live == set(declare.UNAUTHENTICATED_PATHS), (
        f"live non-/api paths {sorted(live)} != allowlist {sorted(declare.UNAUTHENTICATED_PATHS)}"
    )


def _live_routes(app: object) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for route in app.routes:  # type: ignore[attr-defined]
        path = getattr(route, "path", "")
        for method in getattr(route, "methods", set()) or set():
            if method not in ("HEAD", "OPTIONS"):
                out.append((method, path))
    return out


# --- v0.7.5: F42, the gate refuses the shapes it cannot check ----------------------------
#
# F40 closed the *registration paths*. It did not close the *route shapes*: the traversal named no
# registration mechanism, which was true, and assumed a flat object exposing `.path` and `.methods`,
# which was enumeration wearing construction's clothes. Every shape below was reproduced by
# execution, serving real traffic through a gate that reported nothing, in
# `docs/gates/v0.7.5-phase-0.md` §2.
#
# Every test in this block was proven to fail on the unmodified tree by stashing the fix; the output
# is pasted in `docs/gates/v0.7.5-phase-2.md` §2.


async def _ws_handler(websocket: Any) -> None:  # pragma: no cover - never actually served
    return None


F42_SHAPES: tuple[tuple[str, Callable[[Any], None], str], ...] = (
    (
        "include_router",
        lambda app: app.include_router(_undeclared_router()),
        "_IncludedRouter",
    ),
    (
        "mount_subapp",
        lambda app: app.mount("/api/sub", FastAPI(docs_url=None, redoc_url=None)),
        "Mount",
    ),
    (
        "mount_staticfiles",
        lambda app: app.mount("/api/static", StaticFiles(directory=str(PKG))),
        "Mount",
    ),
    (
        "websocket",
        lambda app: app.add_api_websocket_route("/api/undeclared-ws", _ws_handler),
        "APIWebSocketRoute",
    ),
)


def _undeclared_router() -> APIRouter:
    router = APIRouter()
    router.add_api_route("/api/undeclared-via-router", _handler, methods=["GET"])
    return router


def _shape_names(shapes: set[type]) -> list[str]:
    return sorted(f"{shape.__module__}.{shape.__name__}" for shape in shapes)


@pytest.mark.parametrize("name,sabotage,shape", F42_SHAPES, ids=[s[0] for s in F42_SHAPES])
async def test_f42_a_route_shape_the_gate_cannot_check_is_refused(
    store: Store, name: str, sabotage: Callable[[Any], None], shape: str
) -> None:
    """**F42.** Four shapes reached a running process unchecked. Each now stops `create_app`.

    Two of them — both `Mount`s — and the websocket route evade through the **empty-methods**
    branch rather than through a missing `.path`; the `_IncludedRouter` evades through the missing
    `.path`, and only on newer FastAPI. That is why the fix refuses on the **class** instead of
    patching either branch: patching the branch the finding's brief described would have closed one
    shape out of the four.
    """
    with pytest.raises(UndeclaredRouteError) as excinfo:
        await _create_app_with(store, sabotage)
    assert shape in str(excinfo.value), f"{name}: message does not name the offending shape"


@pytest.mark.parametrize("name,sabotage,shape", F42_SHAPES, ids=[s[0] for s in F42_SHAPES])
def test_f42_the_refusal_names_the_offending_class_and_the_way_in(
    name: str, sabotage: Callable[[Any], None], shape: str
) -> None:
    """The message must name the class *and* say where registration belongs.

    A refusal that says only "unknown route shape" tells a contributor that something is wrong and
    not what or where. `type(route).__module__` and `type(route).__name__` identify the object;
    naming `DeclaredRoutes` identifies the fix.
    """
    app = FastAPI(docs_url=None, redoc_url=None)
    sabotage(app)
    with pytest.raises(UndeclaredRouteError) as excinfo:
        declare.assert_every_route_is_declared(app)
    message = str(excinfo.value)
    assert shape in message
    assert message.startswith(("fastapi.routing.", "starlette.routing.")), message
    assert "DeclaredRoutes" in message
    assert "KNOWN_ROUTE_SHAPES" in message


def test_f42_an_untouched_app_is_not_refused() -> None:
    """**The control.** Half of F42's evidence is worthless without it.

    A bare `FastAPI()` carries an undeclared `/docs`, so a probe built on one would make every
    result look like a catch — the first probe of this finding was invalid for exactly that reason.
    This app matches `create_app`: `docs_url=None, redoc_url=None`, one declared route.
    """
    app = FastAPI(docs_url=None, redoc_url=None)
    app.get("/healthz")(_handler)
    declare.assert_every_route_is_declared(app)  # must not raise


def test_f42_a_head_only_route_is_refused_because_it_was_asked_for_explicitly() -> None:
    """v0.7.4 skipped `HEAD` unconditionally, on the theory that FastAPI synthesises it.

    It does not: a `GET`-declared `APIRoute` carries `{'GET'}` alone (see the pair test below).
    A `HEAD` that is a route's **sole** method was written by hand and is a declaration like any
    other.
    """
    app = FastAPI(docs_url=None, redoc_url=None)
    app.add_api_route("/api/undeclared-head", _handler, methods=["HEAD"])
    with pytest.raises(UndeclaredRouteError) as excinfo:
        declare.assert_every_route_is_declared(app)
    assert "HEAD /api/undeclared-head" in str(excinfo.value)


def test_f42_a_get_plus_head_pair_is_not_double_checked() -> None:
    """The other direction of the same rule, and the reason it is narrowed rather than removed.

    Starlette's own `Route` synthesises `HEAD` alongside `GET` — `/openapi.json`'s redirect (ADR
    #535) is the live example, carrying `{'GET', 'HEAD'}`. That `HEAD` is not a separate declaration
    and never was, so checking it would demand a declaration for a verb nobody wrote. `/healthz` is
    in `UNAUTHENTICATED_PATHS`, so a refusal here would name it.
    """
    app = FastAPI(docs_url=None, redoc_url=None)
    app.add_api_route("/healthz", _handler, methods=["GET", "HEAD"])
    declare.assert_every_route_is_declared(app)  # must not raise

    # …and the narrowing is real: drop the GET and the same HEAD is refused.
    solo = FastAPI(docs_url=None, redoc_url=None)
    solo.add_api_route("/api/head-alone", _handler, methods=["HEAD"])
    with pytest.raises(UndeclaredRouteError):
        declare.assert_every_route_is_declared(solo)


def test_f42_options_is_never_synthesised_so_nothing_exempts_it() -> None:
    """v0.7.4 exempted `OPTIONS` as well. Confirmed by execution: it fires on nothing.

    FastAPI does not put `OPTIONS` in `route.methods`, so the exemption never applied to a real
    route — and an `OPTIONS` route someone registers deliberately must declare itself. The
    exemption is gone; this test is what stops it coming back as a "harmless" symmetry with `HEAD`.
    """
    app = FastAPI(docs_url=None, redoc_url=None)
    app.get("/healthz")(_handler)
    for route in app.routes:
        if getattr(route, "path", None) == "/healthz":
            assert "OPTIONS" not in (getattr(route, "methods", None) or set())

    explicit = FastAPI(docs_url=None, redoc_url=None)
    explicit.add_api_route("/api/undeclared-options", _handler, methods=["OPTIONS"])
    with pytest.raises(UndeclaredRouteError) as excinfo:
        declare.assert_every_route_is_declared(explicit)
    assert "OPTIONS /api/undeclared-options" in str(excinfo.value)


# --- F43: an empty method set is unverifiable, and unverifiable means refused ------------


def _empty_method_route(path: str = "/admin/backdoor") -> Route:
    """A `Route` of a **known** shape carrying no verb — the F43 shape.

    Deliberately built by hand rather than through any registration helper: FastAPI's own
    non-decorator helper asserts a non-empty method list, and `DeclaredRoutes` passes literal
    verbs, so neither can produce this. The two reachable paths are appending one of these to
    `router.routes` and clearing `methods` after registration, and both are exercised below.
    """
    return Route(path, _handler, methods=[])


def test_f43_a_known_shape_with_no_methods_is_refused() -> None:
    """**F43.** The route the v0.7.5 gate neither checked nor refused.

    `assert_every_route_is_declared` iterates `route.methods`; over an empty set that loop runs
    **zero times**, so the route fell through the whole check silently. Its type *is* in
    `KNOWN_ROUTE_SHAPES`, so F42's refusal does not fire either — this is the gap between the two
    findings, and it is why the shape check alone did not make the completeness claim true.

    Proven to fail on the unmodified tree: with the `if not methods:` branch removed from
    `declare.assert_every_route_is_declared`, this test does not raise and fails on the
    `pytest.raises` assertion (`docs/gates/v0.8.0-phase-2.md` §2).
    """
    app = FastAPI(docs_url=None, redoc_url=None)
    app.router.routes.append(_empty_method_route())
    with pytest.raises(UndeclaredRouteError) as excinfo:
        declare.assert_every_route_is_declared(app)
    message = str(excinfo.value)
    assert "/admin/backdoor" in message
    assert "empty method set" in message
    assert "DeclaredRoutes" in message, "the refusal must say where registration belongs"


def test_f43_clearing_methods_after_registration_is_refused_too() -> None:
    """The second reachable path, and the one a real defect would take.

    Appending a bare `Route` is conspicuous. Mutating `methods` on a route that was registered
    correctly is not: the declaration ran, the gate saw `{'GET'}`, and the emptying happens
    afterwards. The result-inspecting traversal is the only thing positioned to catch it, which is
    exactly the argument F40 made for having it at all.
    """
    app = FastAPI(docs_url=None, redoc_url=None)
    app.get("/healthz")(_handler)
    declare.assert_every_route_is_declared(app)  # the control: it passes before the mutation

    target = next(r for r in app.router.routes if getattr(r, "path", None) == "/healthz")
    target.methods = set()  # type: ignore[attr-defined]
    with pytest.raises(UndeclaredRouteError) as excinfo:
        declare.assert_every_route_is_declared(app)
    assert "/healthz" in str(excinfo.value)


def test_f43_the_unreachable_construction_paths_stay_unreachable() -> None:
    """Reachability, asserted rather than described.

    The finding is **latent** — no route in this repository is registered either way — and that
    claim is only worth making if the two paths said to be closed really are. FastAPI's own
    non-decorator registration helper asserts a non-empty method list; `DeclaredRoutes` passes
    literal verbs. If a dependency upgrade ever relaxed the first, this test says so.
    """
    app = FastAPI(docs_url=None, redoc_url=None)
    with pytest.raises(AssertionError):
        app.add_api_route("/api/x", _handler, methods=[])

    for verb in ("get", "post", "delete"):
        source = inspect.getsource(getattr(DeclaredRoutes, verb))
        assert f'require_declaration("{verb.upper()}"' in source, (
            f"DeclaredRoutes.{verb} no longer passes a literal verb to the gate, so it could now "
            "produce the empty method set F43 is about"
        )


def test_f43_an_untouched_app_is_not_refused() -> None:
    """**The control.** Without it the four assertions above prove only that the gate raises.

    Same posture as `create_app`: `docs_url=None, redoc_url=None`, and routes that carry verbs.
    """
    app = FastAPI(docs_url=None, redoc_url=None)
    app.get("/healthz")(_handler)
    app.add_api_route("/openapi.json", _handler, methods=["GET", "HEAD"])
    declare.assert_every_route_is_declared(app)  # must not raise


async def test_f43_every_path_served_today_still_registers(store: Store) -> None:
    """The live control: the gate got stricter and the served surface did not move.

    The sibling of `test_f42_every_path_served_today_still_registers`, repeated for this finding
    because a refusal added in the per-route loop is exactly the kind of change that could reject a
    route the appliance depends on — and `create_app` calls this gate before returning, so the
    failure mode is an appliance that does not start.
    """
    _engine, _queue, app = await authutil.make_env(store)
    served = _live_routes(app)
    # v0.13.0: 52 -> 88. Every one of the 36 new pairs was a **static UI module** (ADR #175).
    # v0.14.0: 88 -> 90, and both new pairs are static UI modules too — `app/views/model.js` and
    # `app/views/verdict.js`.
    # v0.15.3: 90 -> 93, and all three again are static UI modules — `app/widgets/icons.js` (the
    # drawn icon family, #236), `app/signin/password.js` (the confirmation, meter and reveal the
    # sign-in card and the account screen share, V.2) and `app/views/broker/situations/why.js` (the
    # redesigned "Why these
    # were grouped", V.6). The four `views/*.js` that became `views/parts/*.js` (#239) are a
    # rename and net zero. **No `/api` route was added, removed or renamed by this
    # release either**, which is the property this count is really guarding and which the
    # assertion below states directly: a release that repaired the lockout, redrew the console and
    # made it responsive changed the served API surface by exactly nothing. What DID change is the
    # shape of two existing responses (`/api/me` and the login route gained `password_policy`;
    # `/api/users` rows gained `sole_admin`) — a body, not a path, and the behaviour-identity
    # record is where that is pinned.
    # v0.16.0: 93 -> 100. **Five of the seven are `/api` routes** — the first release since
    # v0.13.0 to add one at all. Move, merge, operator-split, name and the zombie clear: five
    # gestures, five routes, five declarations rather than one overloaded route that would need
    # none of them (DECISIONS #255, #260). The other two are static UI modules,
    # `app/views/broker/situations/lifecycle.js` (the gestures, their confidence control and the
    # history list)
    # and `app/views/broker/situations/members.js` (the member table, split out when the situations
    # view reached the module-graph guard).
    # v0.16.1: 100 -> 101. **Exactly one, and it is a static UI module**, not an `/api` route:
    # `app/views/broker/situations/card.js`, the situation card, split out when the server-side
    # search pushed
    # `views/broker/situations/situations.js` over the same module-graph guard that produced
    # `members.js` a release
    # earlier (DECISIONS #265) — and `/favicon.svg`, which every page load had been asking for as
    # `/favicon.ico` and getting a 404 (F96). **Neither is an `/api` route**: the search is a query
    # parameter on `GET /api/situations`, and the timeline's two filters are query parameters on
    # `GET /api/timeline`, so the /api surface is unchanged at 49 — which is the property this
    # pair of assertions is really for.
    #
    # v0.16.3: 103 -> 105. Two, and each is exactly one thing:
    # `app/views/broker/network/declare.js`, the
    # three declaration controls, split out for the same module-graph reason `members.js` and
    # `card.js` were; and `DELETE /api/labels/{kind}/{target_id}`, the only /api route this
    # release adds.
    #
    # v0.16.4: 105 -> 108, and all three are **static modules with no /api route between them**.
    # `app/views/broker/situations/judge.js` is the judgement surface, split out of `card.js` when
    # the state-dependent action surface took that file past the module-graph guard — the same
    # reason, for the fourth time (DECISIONS #291, #293) — `app/shell/notices.js` is the top bar's
    # bell and health control, which replaced four counter chips (#288, #289), and
    # `views/broker/situations/finder.js`
    # is the search, the tabs and the count cards, split out when they became one block. The /api
    # surface was unchanged at 51 in that release, which is the property this pair of
    # assertions is really for.
    #
    # v0.16.5: 108 -> 111, and this time **one of the three is an /api route**: `POST
    # /api/alarms/clear`, the bulk hand-clear (DECISIONS #301). The /api surface moves 51 -> 52 and
    # the assertion below moves with it, deliberately and once — a release that grows the server's
    # contract must say so here rather than adjust a number quietly. The other two are static
    # modules forced out by the module-graph guard for the fifth and sixth time:
    # `app/shell/health.js` (CPU, memory and storage, out of `notices.js` at 19 005 bytes) and
    # `app/views/broker/situations/bulkclear.js` (out of `judge.js` at 19 499).
    #
    # v0.16.6: 111 -> 114, and **all three are static modules with no /api route between them**,
    # which is the property this pair of assertions is really for. A release that drew charts on
    # four screens added **no route and no route parameter** (DECISIONS #306): the host series were
    # already on `/api/stats`, the marks already on `/api/timeline`, the estate already on
    # `/api/graph`, and the four named quantities already on `/api/promotion`. The /api surface is
    # unchanged at 52.
    #
    # The three: `app/charts/charts.js` (the three chart types), `app/charts/chartdata.js` (their
    # arithmetic, separate because it is pure and is driven directly by tests with no DOM), and
    # `app/views/broker/overview/pulse.js` (the Overview's five bands, out of
    # `views/broker/overview/overview.js` at 22 552
    # bytes against the 17 579-byte guard — the seventh time that guard has chosen a seam).
    # A fourth followed in the same release: `app/views/parts/estate.js`, the Graph screen's second
    # projection and its two derived tables, out of `views/broker/network/graph.js` at the same
    # ceiling — the
    # eighth time, and the first time the seam it chose was the honest boundary between what a test
    # executes and what it cannot (DECISIONS #307, #310). And a fifth,
    # `app/views/broker/network/marks.js`,
    # which is the timeline's half of the same boundary — its five controls, its column chart and
    # its summary (DECISIONS #311). 111 -> 116, all five static, and the /api surface unchanged
    # at 52 through a release that put charts on four screens. And a sixth,
    # `app/views/broker/learning/evidence.js` — the promotion record's four named quantities over
    # time, the
    # verdict's three states, and the three things nothing measures, stated on the screen where
    # someone would look for them (DECISIONS #308). 111 -> 117, all six static.
    #
    # v0.16.7 adds two more, both static and both a split rather than a feature:
    # `app/views/broker/overview/keeping.js` (the Overview's appliance half, #318) and
    # `app/views/broker/overview/severity.js` (the band this release exists for, #312). 117 -> 119,
    # and the /api surface is **unchanged at 52** through the release that adds the count
    # an operator opens the console for — because the census is one more query on a route
    # that was already being read (#316).
    #
    # **v0.18.0: 119 -> 122 served, 52 -> 53 under /api.** Three paths: the route
    # `GET /api/correlation`
    # (Part II): counters over the running scorer's own decisions, so an operator can answer
    # *"is the correlator doing a good job right now?"* without an offline report. Read-only,
    # aggregate, in memory, and never evidence — and `GET /app/views/correlation.js`, the
    # console module that draws it, plus `GET /app/charts/compare.js` — `Bars` and `Map` out of
    # `app/charts/charts.js` at the module-graph ceiling, which the chart-header repair pushed over.
    # Both new modules are static assets like every other one.
    #
    # **v0.19.0: 122 -> 125 served, 53 -> 55 under /api.** Three paths: `GET /api/models` (who is
    # deciding, how far the operator's judgements are from training a model, and the loss curve)
    # and `POST /api/models/register` (turn one of *this appliance's own* fits into a registerable
    # artefact — admin-only, and the body names a run id, never a parameter), plus
    # `GET /app/views/broker/overview/models.js`, the console module that draws them. The register
    # POST is
    # the first HTTP route that can create a `model_version`; what kept that CLI-only was that a
    # request must not be able to assert a model, and it still cannot — see the route's docstring.
    #
    # **v0.21.0: 127 -> 145 served, /api 55 -> 67.** Twelve API routes (nine for the
    # maintenance-window resource and its operations, two for organizations, one for time
    # zones) and six static console modules. The count is a ratchet, not a limit: a release
    # that adds a route changes this line in the same commit, which is what makes the surface
    # a reviewable diff rather than a thing that grows quietly.
    #
    # **v0.20.0: 125 -> 127 served, /api unchanged at 55.** Two static assets and **no API route**:
    # `GET /app/views/broker/situations/restructure.js` (the three restructuring gestures, off
    # `lifecycle.js`)
    # and `GET /app/views/broker/situations/decide.js` (the decision bar, off `judge.js`), both at
    # the module-graph ceiling. A release that rearranged the console this much and added no route
    # to do it is the fact worth recording here.
    # **v0.22.0: 148 -> 168 served, /api 68 -> 84.** Sixteen API routes — `GET /api/resources`
    # (the host series over the window asked for, F154), three `/api/activity/*` reads (F155),
    # `GET /api/elements/{ne_id}` (the graph's element panel), four acknowledgements (notice
    # snooze/restore, the list of notices, the "outlived a window" ack) and seven catalogue routes
    # (read, tree, rules, rule write and withdraw, import and withdraw-imported) — and four more
    # static modules net: seven added (`info`, `layout`, `netgraph`, `parts/element`,
    # `parts/oidtree`, `parts/importbox`, `parts/mwdetail`), three removed with d3 (`vendor.js`,
    # the d3 bundle, `parts/estate.js`).
    # **v0.23.0: 168 -> 178 served, /api 84 -> 88.** Four API routes — `GET /api/activity/active`
    # (active alarms over time, #393), `GET /api/activity/top` (the Top 10), `GET /api/inventory`
    # and `GET /api/elements/{ne_id}/components` (the Entities screen, #395) — and six static
    # modules: `stack`, `parts/sitsummary`, `parts/topassets`, `parts/tlfilters`,
    # `parts/sequence`, `parts/nedetail`.
    # v0.25.0: 178 -> 190 and 88 -> 96 — eight /api pairs (photos, display names, per-subject
    # access; ADR #401-#403) and four UI modules net (seven added, users/tokens/governance gone).
    # v0.26.0: 190 -> 207 and 96 -> 107 — eleven /api pairs (the decider, autonomy, severity, the
    # search and the judge; ADRs #405, #412, #413) and six UI modules (ADR #414).
    # v0.27.0: 207 -> 210 and 107 -> 108 — one /api pair (an answer to a proposal, ADR #428) and
    # two UI modules net (the league's three added, `shippedjudge` gone; ADR #427).
    # v0.29.0: 210 -> 211 — one UI module, `views/broker/maintenance/mwwhen.js` (the maintenance
    # form's card 2, ADR
    # #440); no /api pair (the brief judge is a query parameter on `GET /api/judge`).
    # v0.30.0: 211 -> 227 and 108 -> 117 — nine /api pairs (SNMP, email, recovery, the reference;
    # ADRs #444-#446), six UI modules and the sign-in artwork.
    # Unreleased: 227 -> 228 — one UI module, `views/broker/overview/pipeline.js` (the trap
    # pipeline, ADRs #450,
    # #451); no /api pair (the KPI is set through `POST /api/config`, the pipeline read through
    # `/api/stats` and `/api/resources`).
    # Unreleased: 228 -> 229 and 117 -> 118 — `POST /api/users/{uid}/password-reset` (ADR #453): an
    # admin replaces a password with a one-time one, and never reads one.
    # Unreleased: 229 -> 249 and 118 -> 132 — the NOC plane (ADRs #454-#458): fourteen /api pairs
    # (the vault, its custodians and agents, leases) and six UI modules (the Broker | NOC switch,
    # the Secrets screen and the four parts it composes).
    # Unreleased: 249 -> 267 and 132 -> 143 — NOC cases (ADRs #459-#461): eleven /api pairs (the
    # queue, the KPIs, a case and its five acts, its feed, the people a post may name) and seven
    # UI modules (Cases, KPIs, and a case's clocks, form, acts, feed and detail).
    # Unreleased: 267 -> 275 and 143 -> 150 — the executor and playbooks (ADRs #462, #463): seven
    # /api pairs (an act on a device, forgetting a host key, five playbook routes) and one UI
    # module (the Playbooks screen).
    # Unreleased: 275 -> 290 and 150 -> 165 — the agents and MCP (ADRs #465-#467): fifteen /api
    # pairs (the organization, an agent and its nine acts, a run and its report, routing and
    # escalating a case, the MCP endpoint).
    # Unreleased: 290 -> 302, /api unchanged — the NOC plane redrawn (ADR #468): twelve UI modules
    # (the roster, Agents, Organization, an agent's parts, a case's milestones and assignment).
    # Unreleased: 302 -> 335 and 165 -> 187 — the NOC's overview, its grants and an AI key's
    # models (ADRs #470, #471: three /api pairs, five UI modules), and the customers' books (ADR
    # #473: nineteen /api pairs, six UI modules).
    # Unreleased: 335 -> 338 and 187 -> 188 — ending a customer (ADR #477: one /api pair) and two
    # UI modules (a local Ollama's models; moving an agent in the chart).
    # Unreleased: 338 -> 339 and 188 -> 189 — sending a case's customer update (ADR #478).
    # Unreleased: 339 -> 341, /api unchanged — the console's identity (ADR #479): the brand mark's
    # module (`app/shell/logo.js`) and the vendored typeface (`vendor/inter-5.3.0.latin.woff2`).
    # Unreleased: 341 -> 348 and 189 -> 193 — Start working this opens a case (ADR #480: one /api
    # pair), a customer's email (ADR #481: three /api pairs) and three UI modules (a customer's
    # Access and Email, and the credential list they share with the vault).
    # Unreleased: 348 -> 354 and 193 -> 197 — two-factor sign-in (ADR #482: four /api pairs and
    # one UI module), the Overview before the first trap (ADR #483: one UI module), and Learning
    # (ADR #484: two UI modules in, Labelling's and Corpus's out).
    # Unreleased: 354 -> 357 and 197 -> 200 — the audit log's facets (ADR #486), and finding and
    # trying a local Ollama (ADR #487).
    # Unreleased: 357 -> 360 and 200 -> 201 — the merge picker's related situations (ADR #489: one
    # /api pair), the NOC's three set-up panels and a person's Security tab (ADR #490: two UI
    # modules).
    # Unreleased: 360 -> 362 and 201 -> 202 — routines (ADR #492): running one on a case (one /api
    # pair), and the screen's two modules in place of Playbooks' one.
    # Unreleased: 362 -> 377 and 202 -> 210 — brokers (ADRs #494-#497): the list, one broker,
    # adding, changing, removing one, its proxy's token, moving an element and the proxy's door
    # (eight /api pairs), and seven console modules (the brokers, their screens, the heading).
    # Unreleased: 377 -> 379 and 210 -> 211 — one person's customers (ADR #499): `POST
    # /api/scope/subject` (one /api pair) and its console module
    # (`views/admin/people/custscope.js`). Unreleased: 379 -> 382 and 211 -> 213 — a case's email
    # (ADR #500): `POST …/email` and `GET …/email/draft` (two /api pairs) and the editor
    # (`views/noc/cases/caseemail.js`). Unreleased: 382 -> 384 and 213 -> 214 — an earlier version
    # of a routine (ADR #501) and a customer's Routines tab (`views/noc/customers/custroutines.js`).
    # Unreleased: 384 -> 385 and 214 -> 214 — the maintenance board
    # (`views/broker/maintenance/mwboard.js`, ADR #503)
    # Unreleased: 385 -> 416 and 214 -> 214 — the stylesheet in parts (ADR #504): `style.css` became
    # the 32 sheets of `styles/`, each served
    # Unreleased: 416 -> 419 and 214 -> 215 — ADR #507 renames a customer (POST
    # /api/organizations/{organization_id}/name); ADR #507 and #509 serve customers/custhead.js and
    # markdown.js
    # Unreleased: 419 -> 421 and 215 -> 217 — ADR #510 signs a mailbox in with Microsoft (POST
    # /api/mail/oauth/start and /poll)
    # Unreleased: 421 -> 424 and 217 -> 219 — ADR #510: a customer's mailbox tried and kept (two
    # routes) and the shared wizard, app/widgets/mailwizard.js
    # Unreleased: 424 -> 425 — ADR #510: the Microsoft sign-in, app/signin/mssignin.js, split from
    # the wizard at the module byte budget
    # Unreleased: 425 -> 440 and 219 -> 221 — the proxy's eight downloads (ADR #512), a release to
    # agents (#515) and the refused traps' summary (#516), and five console modules
    # Unreleased: 444 -> 447 — ADR #525: a broker's own SNMP policy (read, save, follow the Default)
    # Unreleased: 447 -> 448 — ADR #526: Settings → System's rows and cards, settings/setrows.js
    # Unreleased: 448 -> 454 — ADR #533: a routine's guide and a draft's check, a person's
    # profile, and three console modules (`admin/profile`, `parts/routinerun`, `parts/routinedoc`)
    # ADR #535: 454 -> 455 — the schema at `/api/openapi.json`, for a signed-in caller; the old
    # address stays, as a redirect to it
    # ADR #540: 455 -> 464 — availability: its read, thresholds and records, a broker's part (read
    # and set), `/api/metrics`, and three console modules (`availability`, `availrecords`,
    # `brokeravail`)
    # ADR #542: 464 -> 467 — the hand-over to a standby, the pods' size, and their console
    # module (`availcluster`)
    # ADR #550: 467 -> 468 — the console module that says why no Ollama answered (`ollamahelp`)
    # ADR #556: 468 -> 472 — `POST /api/availability/act` and three console modules (`availtopo`,
    # `availdetail`, `availfixes`)
    # ADR #564: 479 -> 480, one static UI module — `app/widgets/fold.js`, a form's closed part.
    # ADRs #570-#574: 480 -> 516 — single sign-on: twenty-six /api pairs (a sign-in and a
    # confirmation at the provider, its settings, a person's way in, SCIM 2.0's fifteen), seven UI
    # modules, a stylesheet, and the page a confirmation's window ends on with its script.
    # ADRs #579-#583: 516 -> 542 — a customer's plugins: fourteen /api pairs, nine UI modules, two
    # more of the routines' (the step that uses one, the tree), a stylesheet.
    # ADR #584: 542 -> 544 — a case's ticket, and the UI module that shows it (`casetickets`).
    # ADR #587: 544 -> 557 — a customer's service level: five /api pairs, five UI modules, a
    # stylesheet, and two modules cut out of others to be shared (`files`, `zones`).
    # ADRs #588-#592: 557 -> 565 — the console's review: seven UI modules (`dialog`, `disclosure`,
    # `mergebox`, `sections`, `networks`, `providers`, `availroutes`) and a stylesheet.
    # ADRs #594-#596: 565 -> 575 — what a check brought to a case (a file, its trace, the readings),
    # six UI modules (the trace, its picture, the evidence, numbers, the run, a step's), a sheet.
    # ADRs #602-#604: 575 -> 587 — any file in a case: five /api pairs (its list, a file's text and
    # what changed, attaching, taking out) and seven UI modules, six of them in `views/noc/files`.
    # ADRs #605-#611: 587 -> 617 — seventeen /api pairs (how a broker hears its devices, their
    # syslog, a cable by hand, a case's impact, a customer's records and audit rows), twelve UI
    # modules, and the file gNMIc runs from.
    # ADRs #612-#614: 617 -> 637 — thirteen /api pairs (a broker's access, its share with the NOC
    # and its collector; the circuits as they are now), five UI modules and two stylesheets.
    # ADR #621: 639 -> 644 — what a RADIUS file says, and four UI modules that draw it.
    assert len(served) == 644, f"the served surface moved: {len(served)} method/path pairs"
    api_pairs = {(method, path) for method, path in served if path.startswith("/api")}
    # **v0.19.0: 53 -> 55.** `GET /api/models` and `POST /api/models/register`: what the
    # models are doing, and turning one of this appliance's own fits into an artefact.
    # Unreleased: 224 -> 227, a broker's own SNMP policy (ADR #525).
    # Unreleased: 227 -> 230, a routine's guide, a draft's check and a person's profile (#533).
    # ADR #535: 230 -> 231, the schema for a signed-in caller (`GET /api/openapi.json`).
    # ADR #540: 231 -> 237, availability, its thresholds and records, a broker's, the metrics.
    # ADR #542: 237 -> 239, the hand-over to a standby and the pods' size.
    # ADR #556: 239 -> 240, a check's fix: a backup now, a restore rehearsed.
    # ADRs #570-#574: 240 -> 266, single sign-on's eleven and SCIM 2.0's fifteen.
    # ADRs #579-#583: 266 -> 280, a customer's plugins: twelve, and their use on a case, two.
    # ADR #584: 280 -> 281, a case's ticket.
    # ADR #587: 281 -> 286, a customer's service level and its circuits' outages.
    # ADRs #594-#595: 286 -> 289, a case's readings, a file on it and its trace.
    # ADR #602: 289 -> 294, a case's files: listed, read, compared, attached, taken out.
    # ADRs #605-#606: 294 -> 304, who answers (three), a broker's syslog and what devices logged.
    # ADRs #608, #609, #611: 304 -> 311, two for cables, a case's impact, a customer's records.
    # ADRs #612-#614: 311 -> 324, a broker's access, its share and collector; circuits as they are.
    assert len(api_pairs) == 325, (
        f"the /api surface moved: {len(api_pairs)} pairs. v0.16.0 adds exactly five — the "
        f"operator's five gestures — v0.16.2 adds exactly one, `POST …/promote` (DECISIONS #273), "
        f"v0.16.5 adds exactly one, `POST /api/alarms/clear` (DECISIONS #301), "
        f"v0.16.3 adds exactly one, `DELETE /api/labels/{{kind}}/{{target_id}}` — the revert, "
        f"without which a declaration is one nobody makes (DECISIONS #284) — and "
        f"v0.13.0/v0.14.0/v0.15.3 added none at all. A change here means something else happened."
    )
    for _method, path in served:
        route = next(r for r in app.routes if getattr(r, "path", None) == path)  # type: ignore[attr-defined]
        assert getattr(route, "methods", None), f"{path} carries no verb, which F43 now refuses"


async def test_f42_the_live_app_produces_exactly_the_known_shapes(store: Store) -> None:
    """**The half that generalises — read this before changing `KNOWN_ROUTE_SHAPES`.**

    The specific hole is fifteen lines. The lesson is that a guard depending on an unpinned
    dependency's internal representation can regress with **no commit and no failing test**: the
    `include_router` shape was refused on `fastapi==0.115.0`, the floor of this project's own pin,
    and skipped on `0.141.1` (`docs/gates/v0.7.5-phase-0.md` §2.4). `pyproject.toml` carries no
    upper bound, and `uv.lock` moves whenever it is upgraded.

    So this asserts the set of route classes a **real** `create_app` produces is exactly the known
    set. A FastAPI upgrade that changes the representation then fails here loudly, naming the new
    class, on the day of the upgrade — instead of silently widening the hole.

    **`KNOWN_ROUTE_SHAPES` is enumeration**, stated plainly because the same honesty was demanded of
    the documentation guard in v0.7.4. This test is what makes the enumeration *maintained* rather
    than merely written down, and it is not a substitute for it being a list. Its limit is recorded
    on `docs/ROADMAP.md`: it detects a **new shape**, not a **changed meaning**. If a future
    `APIRoute` carried its verbs somewhere other than `.methods`, the shape set would be unchanged
    and the gate would quietly check nothing.
    """
    _engine, _queue, app = await authutil.make_env(store)
    live = {type(route) for route in app.routes}  # type: ignore[attr-defined]
    known = set(declare.KNOWN_ROUTE_SHAPES)
    assert live == known, (
        "the shapes a real create_app produces are no longer exactly declare.KNOWN_ROUTE_SHAPES:\n"
        f"  produced but not known: {_shape_names(live - known)}\n"
        f"  known but not produced: {_shape_names(known - live)}\n"
        "If a dependency upgrade changed the representation, do NOT widen the tuple until the "
        "traversal in assert_every_route_is_declared can check every path and method the new shape "
        "carries. Widening it without that is how the hole F42 closed would reopen."
    )


async def test_f42_every_path_served_today_still_registers(store: Store) -> None:
    """The gate got stricter and no looser: a refusal was added, none was removed.

    If this fails, the served surface has changed — which is a build failure, not a test to update.
    """
    _engine, _queue, app = await authutil.make_env(store)
    served = _live_routes(app)
    # v0.13.0: 52 -> 88. Every one of the 36 new pairs was a **static UI module** (ADR #175).
    # v0.14.0: 88 -> 90, and both new pairs are static UI modules too — `app/views/model.js` and
    # `app/views/verdict.js`.
    # v0.15.3: 90 -> 93, and all three again are static UI modules — `app/widgets/icons.js` (the
    # drawn icon family, #236), `app/signin/password.js` (the confirmation, meter and reveal the
    # sign-in card and the account screen share, V.2) and `app/views/broker/situations/why.js` (the
    # redesigned "Why these
    # were grouped", V.6). The four `views/*.js` that became `views/parts/*.js` (#239) are a
    # rename and net zero. **No `/api` route was added, removed or renamed by this
    # release either**, which is the property this count is really guarding and which the
    # assertion below states directly: a release that repaired the lockout, redrew the console and
    # made it responsive changed the served API surface by exactly nothing. What DID change is the
    # shape of two existing responses (`/api/me` and the login route gained `password_policy`;
    # `/api/users` rows gained `sole_admin`) — a body, not a path, and the behaviour-identity
    # record is where that is pinned.
    # v0.16.0: 93 -> 100. **Five of the seven are `/api` routes** — the first release since
    # v0.13.0 to add one at all. Move, merge, operator-split, name and the zombie clear: five
    # gestures, five routes, five declarations rather than one overloaded route that would need
    # none of them (DECISIONS #255, #260). The other two are static UI modules,
    # `app/views/broker/situations/lifecycle.js` (the gestures, their confidence control and the
    # history list)
    # and `app/views/broker/situations/members.js` (the member table, split out when the situations
    # view reached the module-graph guard).
    # v0.16.1: 100 -> 101. **Exactly one, and it is a static UI module**, not an `/api` route:
    # `app/views/broker/situations/card.js`, the situation card, split out when the server-side
    # search pushed
    # `views/broker/situations/situations.js` over the same module-graph guard that produced
    # `members.js` a release
    # earlier (DECISIONS #265) — and `/favicon.svg`, which every page load had been asking for as
    # `/favicon.ico` and getting a 404 (F96). **Neither is an `/api` route**: the search is a query
    # parameter on `GET /api/situations`, and the timeline's two filters are query parameters on
    # `GET /api/timeline`, so the /api surface is unchanged at 49 — which is the property this
    # pair of assertions is really for.
    #
    # v0.16.3: 103 -> 105. Two, and each is exactly one thing:
    # `app/views/broker/network/declare.js`, the
    # three declaration controls, split out for the same module-graph reason `members.js` and
    # `card.js` were; and `DELETE /api/labels/{kind}/{target_id}`, the only /api route this
    # release adds.
    #
    # v0.16.4: 105 -> 108, and all three are **static modules with no /api route between them**.
    # `app/views/broker/situations/judge.js` is the judgement surface, split out of `card.js` when
    # the state-dependent action surface took that file past the module-graph guard — the same
    # reason, for the fourth time (DECISIONS #291, #293) — `app/shell/notices.js` is the top bar's
    # bell and health control, which replaced four counter chips (#288, #289), and
    # `views/broker/situations/finder.js`
    # is the search, the tabs and the count cards, split out when they became one block. The /api
    # surface was unchanged at 51 in that release, which is the property this pair of
    # assertions is really for.
    #
    # v0.16.5: 108 -> 111, and this time **one of the three is an /api route**: `POST
    # /api/alarms/clear`, the bulk hand-clear (DECISIONS #301). The /api surface moves 51 -> 52 and
    # the assertion below moves with it, deliberately and once — a release that grows the server's
    # contract must say so here rather than adjust a number quietly. The other two are static
    # modules forced out by the module-graph guard for the fifth and sixth time:
    # `app/shell/health.js` (CPU, memory and storage, out of `notices.js` at 19 005 bytes) and
    # `app/views/broker/situations/bulkclear.js` (out of `judge.js` at 19 499).
    #
    # v0.16.6: 111 -> 114, and **all three are static modules with no /api route between them**,
    # which is the property this pair of assertions is really for. A release that drew charts on
    # four screens added **no route and no route parameter** (DECISIONS #306): the host series were
    # already on `/api/stats`, the marks already on `/api/timeline`, the estate already on
    # `/api/graph`, and the four named quantities already on `/api/promotion`. The /api surface is
    # unchanged at 52.
    #
    # The three: `app/charts/charts.js` (the three chart types), `app/charts/chartdata.js` (their
    # arithmetic, separate because it is pure and is driven directly by tests with no DOM), and
    # `app/views/broker/overview/pulse.js` (the Overview's five bands, out of
    # `views/broker/overview/overview.js` at 22 552
    # bytes against the 17 579-byte guard — the seventh time that guard has chosen a seam).
    #
    # **v0.18.0: 119 -> 122 served, 52 -> 53 under /api.** Three paths: the route
    # `GET /api/correlation`
    # (Part II): counters over the running scorer's own decisions, so an operator can answer
    # *"is the correlator doing a good job right now?"* without an offline report. Read-only,
    # aggregate, in memory, and never evidence — and `GET /app/views/correlation.js`, the
    # console module that draws it, plus `GET /app/charts/compare.js` — `Bars` and `Map` out of
    # `app/charts/charts.js` at the module-graph ceiling, which the chart-header repair pushed over.
    # Both new modules are static assets like every other one.
    #
    # **v0.19.0: 122 -> 125 served, 53 -> 55 under /api.** Three paths: `GET /api/models` (who is
    # deciding, how far the operator's judgements are from training a model, and the loss curve)
    # and `POST /api/models/register` (turn one of *this appliance's own* fits into a registerable
    # artefact — admin-only, and the body names a run id, never a parameter), plus
    # `GET /app/views/broker/overview/models.js`, the console module that draws them. The register
    # POST is
    # the first HTTP route that can create a `model_version`; what kept that CLI-only was that a
    # request must not be able to assert a model, and it still cannot — see the route's docstring.
    #
    # **v0.21.0: 127 -> 145 served, /api 55 -> 67.** Twelve API routes (nine for the
    # maintenance-window resource and its operations, two for organizations, one for time
    # zones) and six static console modules. The count is a ratchet, not a limit: a release
    # that adds a route changes this line in the same commit, which is what makes the surface
    # a reviewable diff rather than a thing that grows quietly.
    #
    # **v0.20.0: 125 -> 127 served, /api unchanged at 55.** Two static assets and **no API route**:
    # `GET /app/views/broker/situations/restructure.js` (the three restructuring gestures, off
    # `lifecycle.js`)
    # and `GET /app/views/broker/situations/decide.js` (the decision bar, off `judge.js`), both at
    # the module-graph ceiling. A release that rearranged the console this much and added no route
    # to do it is the fact worth recording here.
    # **v0.23.0: 168 -> 178 served, /api 84 -> 88.** Four API routes — `GET /api/activity/active`
    # (active alarms over time, #393), `GET /api/activity/top` (the Top 10), `GET /api/inventory`
    # and `GET /api/elements/{ne_id}/components` (the Entities screen, #395) — and six static
    # modules: `stack`, `parts/sitsummary`, `parts/topassets`, `parts/tlfilters`,
    # `parts/sequence`, `parts/nedetail`.
    # v0.25.0: 178 -> 190 and 88 -> 96 — eight /api pairs (photos, display names, per-subject
    # access; ADR #401-#403) and four UI modules net (seven added, users/tokens/governance gone).
    # v0.26.0: 190 -> 207 and 96 -> 107 — eleven /api pairs (the decider, autonomy, severity, the
    # search and the judge; ADRs #405, #412, #413) and six UI modules (ADR #414).
    # v0.27.0: 207 -> 210 and 107 -> 108 — one /api pair (an answer to a proposal, ADR #428) and
    # two UI modules net (the league's three added, `shippedjudge` gone; ADR #427).
    # v0.29.0: 210 -> 211 — one UI module, `views/broker/maintenance/mwwhen.js` (the maintenance
    # form's card 2, ADR
    # #440); no /api pair (the brief judge is a query parameter on `GET /api/judge`).
    # v0.30.0: 211 -> 227 and 108 -> 117 — nine /api pairs (SNMP, email, recovery, the reference;
    # ADRs #444-#446), six UI modules and the sign-in artwork.
    # Unreleased: 227 -> 228 — one UI module, `views/broker/overview/pipeline.js` (the trap
    # pipeline, ADRs #450,
    # #451); no /api pair (the KPI is set through `POST /api/config`, the pipeline read through
    # `/api/stats` and `/api/resources`).
    # Unreleased: 228 -> 229 and 117 -> 118 — `POST /api/users/{uid}/password-reset` (ADR #453): an
    # admin replaces a password with a one-time one, and never reads one.
    # Unreleased: 229 -> 249 and 118 -> 132 — the NOC plane (ADRs #454-#458): fourteen /api pairs
    # (the vault, its custodians and agents, leases) and six UI modules (the Broker | NOC switch,
    # the Secrets screen and the four parts it composes).
    # Unreleased: 249 -> 267 and 132 -> 143 — NOC cases (ADRs #459-#461): eleven /api pairs (the
    # queue, the KPIs, a case and its five acts, its feed, the people a post may name) and seven
    # UI modules (Cases, KPIs, and a case's clocks, form, acts, feed and detail).
    # Unreleased: 267 -> 275 and 143 -> 150 — the executor and playbooks (ADRs #462, #463): seven
    # /api pairs (an act on a device, forgetting a host key, five playbook routes) and one UI
    # module (the Playbooks screen).
    # Unreleased: 275 -> 290 and 150 -> 165 — the agents and MCP (ADRs #465-#467): fifteen /api
    # pairs (the organization, an agent and its nine acts, a run and its report, routing and
    # escalating a case, the MCP endpoint).
    # Unreleased: 290 -> 302, /api unchanged — the NOC plane redrawn (ADR #468): twelve UI modules
    # (the roster, Agents, Organization, an agent's parts, a case's milestones and assignment).
    # Unreleased: 302 -> 335 and 165 -> 187 — the NOC's overview, its grants and an AI key's
    # models (ADRs #470, #471: three /api pairs, five UI modules), and the customers' books (ADR
    # #473: nineteen /api pairs, six UI modules).
    # Unreleased: 335 -> 338 and 187 -> 188 — ending a customer (ADR #477: one /api pair) and two
    # UI modules (a local Ollama's models; moving an agent in the chart).
    # Unreleased: 338 -> 339 and 188 -> 189 — sending a case's customer update (ADR #478).
    # Unreleased: 339 -> 341, /api unchanged — the console's identity (ADR #479): the brand mark's
    # module (`app/shell/logo.js`) and the vendored typeface (`vendor/inter-5.3.0.latin.woff2`).
    # Unreleased: 341 -> 348 and 189 -> 193 — Start working this opens a case (ADR #480: one /api
    # pair), a customer's email (ADR #481: three /api pairs) and three UI modules (a customer's
    # Access and Email, and the credential list they share with the vault).
    # Unreleased: 348 -> 354 and 193 -> 197 — two-factor sign-in (ADR #482: four /api pairs and
    # one UI module), the Overview before the first trap (ADR #483: one UI module), and Learning
    # (ADR #484: two UI modules in, Labelling's and Corpus's out).
    # Unreleased: 354 -> 357 and 197 -> 200 — the audit log's facets (ADR #486), and finding and
    # trying a local Ollama (ADR #487).
    # Unreleased: 357 -> 360 and 200 -> 201 — the merge picker's related situations (ADR #489: one
    # /api pair), the NOC's three set-up panels and a person's Security tab (ADR #490: two UI
    # modules).
    # Unreleased: 360 -> 362 and 201 -> 202 — routines (ADR #492): running one on a case (one /api
    # pair), and the screen's two modules in place of Playbooks' one.
    # Unreleased: 362 -> 377 and 202 -> 210 — brokers (ADRs #494-#497): the list, one broker,
    # adding, changing, removing one, its proxy's token, moving an element and the proxy's door
    # (eight /api pairs), and seven console modules (the brokers, their screens, the heading).
    # Unreleased: 377 -> 379 and 210 -> 211 — one person's customers (ADR #499): `POST
    # /api/scope/subject` (one /api pair) and its console module
    # (`views/admin/people/custscope.js`). Unreleased: 379 -> 382 and 211 -> 213 — a case's email
    # (ADR #500): `POST …/email` and `GET …/email/draft` (two /api pairs) and the editor
    # (`views/noc/cases/caseemail.js`). Unreleased: 382 -> 384 and 213 -> 214 — an earlier version
    # of a routine (ADR #501) and a customer's Routines tab (`views/noc/customers/custroutines.js`).
    # Unreleased: 384 -> 385 and 214 -> 214 — the maintenance board
    # (`views/broker/maintenance/mwboard.js`, ADR #503)
    # Unreleased: 385 -> 416 and 214 -> 214 — the stylesheet in parts (ADR #504): `style.css` became
    # the 32 sheets of `styles/`, each served
    # Unreleased: 416 -> 419 and 214 -> 215 — ADR #507 renames a customer (POST
    # /api/organizations/{organization_id}/name); ADR #507 and #509 serve customers/custhead.js and
    # markdown.js
    # Unreleased: 419 -> 421 and 215 -> 217 — ADR #510 signs a mailbox in with Microsoft (POST
    # /api/mail/oauth/start and /poll)
    # Unreleased: 421 -> 424 and 217 -> 219 — ADR #510: a customer's mailbox tried and kept (two
    # routes) and the shared wizard, app/widgets/mailwizard.js
    # Unreleased: 424 -> 425 — ADR #510: the Microsoft sign-in, app/signin/mssignin.js, split from
    # the wizard at the module byte budget
    # Unreleased: 425 -> 440 and 219 -> 221 — the proxy's eight downloads (ADR #512), a release to
    # agents (#515) and the refused traps' summary (#516), and five console modules
    # Unreleased: 444 -> 447 — ADR #525: a broker's own SNMP policy (read, save, follow the Default)
    # Unreleased: 447 -> 448 — ADR #526: Settings → System's rows and cards, settings/setrows.js
    # Unreleased: 448 -> 454 — ADR #533: a routine's guide and a draft's check, a person's
    # profile, and three console modules (`admin/profile`, `parts/routinerun`, `parts/routinedoc`)
    # ADR #535: 454 -> 455 — the schema at `/api/openapi.json`, for a signed-in caller; the old
    # address stays, as a redirect to it
    # ADR #540: 455 -> 464 — availability: its read, thresholds and records, a broker's part (read
    # and set), `/api/metrics`, and three console modules (`availability`, `availrecords`,
    # `brokeravail`)
    # ADR #542: 464 -> 467 — the hand-over to a standby, the pods' size, and their console
    # module (`availcluster`)
    # ADR #550: 467 -> 468 — the console module that says why no Ollama answered (`ollamahelp`)
    # ADR #556: 468 -> 472 — `POST /api/availability/act` and three console modules (`availtopo`,
    # `availdetail`, `availfixes`)
    # ADR #564: 479 -> 480, one static UI module — `app/widgets/fold.js`, a form's closed part.
    # ADRs #570-#574: 480 -> 516 — single sign-on: twenty-six /api pairs (a sign-in and a
    # confirmation at the provider, its settings, a person's way in, SCIM 2.0's fifteen), seven UI
    # modules, a stylesheet, and the page a confirmation's window ends on with its script.
    # ADRs #579-#583: 516 -> 542 — a customer's plugins: fourteen /api pairs, nine UI modules, two
    # more of the routines' (the step that uses one, the tree), a stylesheet.
    # ADR #584: 542 -> 544 — a case's ticket, and the UI module that shows it (`casetickets`).
    # ADR #587: 544 -> 557 — a customer's service level: five /api pairs, five UI modules, a
    # stylesheet, and two modules cut out of others to be shared (`files`, `zones`).
    # ADRs #588-#592: 557 -> 565 — the console's review: seven UI modules (`dialog`, `disclosure`,
    # `mergebox`, `sections`, `networks`, `providers`, `availroutes`) and a stylesheet.
    # ADRs #594-#596: 565 -> 575 — what a check brought to a case (a file, its trace, the readings),
    # six UI modules (the trace, its picture, the evidence, numbers, the run, a step's), a sheet.
    # ADRs #602-#604: 575 -> 587 — any file in a case: five /api pairs (its list, a file's text and
    # what changed, attaching, taking out) and seven UI modules, six of them in `views/noc/files`.
    # ADRs #605-#611: 587 -> 617 — seventeen /api pairs (how a broker hears its devices, their
    # syslog, a cable by hand, a case's impact, a customer's records and audit rows), twelve UI
    # modules, and the file gNMIc runs from.
    # ADRs #612-#614: 617 -> 637 — thirteen /api pairs (a broker's access, its share with the NOC
    # and its collector; the circuits as they are now), five UI modules and two stylesheets.
    # ADR #621: 639 -> 644 — what a RADIUS file says, and four UI modules that draw it.
    assert len(served) == 644, f"the served surface moved: {len(served)} method/path pairs"
    api_pairs = {(method, path) for method, path in served if path.startswith("/api")}
    # **v0.19.0: 53 -> 55.** `GET /api/models` and `POST /api/models/register`: what the
    # models are doing, and turning one of this appliance's own fits into an artefact.
    # Unreleased: 224 -> 227, a broker's own SNMP policy (ADR #525).
    # Unreleased: 227 -> 230, a routine's guide, a draft's check and a person's profile (#533).
    # ADR #535: 230 -> 231, the schema for a signed-in caller (`GET /api/openapi.json`).
    # ADR #540: 231 -> 237, availability, its thresholds and records, a broker's, the metrics.
    # ADR #542: 237 -> 239, the hand-over to a standby and the pods' size.
    # ADR #556: 239 -> 240, a check's fix: a backup now, a restore rehearsed.
    # ADRs #570-#574: 240 -> 266, single sign-on's eleven and SCIM 2.0's fifteen.
    # ADRs #579-#583: 266 -> 280, a customer's plugins: twelve, and their use on a case, two.
    # ADR #584: 280 -> 281, a case's ticket.
    # ADR #587: 281 -> 286, a customer's service level and its circuits' outages.
    # ADRs #594-#595: 286 -> 289, a case's readings, a file on it and its trace.
    # ADR #602: 289 -> 294, a case's files: listed, read, compared, attached, taken out.
    # ADRs #605-#606: 294 -> 304, who answers (three), a broker's syslog and what devices logged.
    # ADRs #608, #609, #611: 304 -> 311, two for cables, a case's impact, a customer's records.
    # ADRs #612-#614: 311 -> 324, a broker's access, its share and collector; circuits as they are.
    assert len(api_pairs) == 325, (
        f"the /api surface moved: {len(api_pairs)} pairs. v0.16.0 adds exactly five — the "
        f"operator's five gestures — v0.16.2 adds exactly one, `POST …/promote` (DECISIONS #273), "
        f"v0.16.5 adds exactly one, `POST /api/alarms/clear` (DECISIONS #301), "
        f"v0.16.3 adds exactly one, `DELETE /api/labels/{{kind}}/{{target_id}}` — the revert, "
        f"without which a declaration is one nobody makes (DECISIONS #284) — and "
        f"v0.13.0/v0.14.0/v0.15.3 added none at all. A change here means something else happened."
    )
    paths = {path for _method, path in served}
    for public in declare.UNAUTHENTICATED_PATHS:
        assert public in paths, f"{public} is no longer served"


# --- completeness, driven from the live app so it cannot drift ---------------------------


def _live_api_routes(app: object) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for route in app.routes:  # type: ignore[attr-defined]
        path = getattr(route, "path", "")
        if not path.startswith("/api"):
            continue
        for method in getattr(route, "methods", set()) or set():
            if method not in ("HEAD", "OPTIONS"):
                out.append((method, path))
    return out


async def test_every_api_route_declares_a_scope_posture(store: Store) -> None:
    """The sibling of `test_rbac.py::test_every_api_route_is_in_the_permission_map`.

    Extended, not replaced: `ROUTE_PERMISSIONS` keeps its own completeness test and its own
    authority. This one asks the second question F34 showed nobody was asking.
    """
    _engine, _queue, app = await authutil.make_env(store)
    undeclared = [
        f"{method} {path}"
        for method, path in _live_api_routes(app)
        if (method, path) not in rbac.PUBLIC_ROUTES and (method, path) not in rbac.ROUTE_SCOPE
    ]
    assert not undeclared, f"/api routes with no declared scope posture: {undeclared}"


async def test_no_scope_declaration_is_dead(store: Store) -> None:
    """A posture for a route that no longer exists would quietly stop meaning anything."""
    _engine, _queue, app = await authutil.make_env(store)
    live = set(_live_api_routes(app))
    dead = [f"{method} {path}" for method, path in rbac.ROUTE_SCOPE if (method, path) not in live]
    assert not dead, f"ROUTE_SCOPE declares routes that are not registered: {dead}"


def test_admin_only_is_derived_from_permissions_in_both_directions() -> None:
    """`admin_only` is a claim about `PERMISSIONS`, re-derived here as well as at import.

    A second authority would be a second thing to keep true. This is the same assertion `rbac.py`
    makes when it is imported, restated where a reader looking for tests will find it.
    """
    for route, posture in rbac.ROUTE_SCOPE.items():
        admin_capability = rbac.PERMISSIONS[rbac.ROUTE_PERMISSIONS[route]] == "admin"
        assert (posture == "admin_only") == admin_capability, (route, posture)


def test_every_unscoped_declaration_carries_a_written_justification() -> None:
    """`"unscoped"` is the posture that can hide a defect, so each one must state why.

    A comment is not a proof — the behavioural test below is — but an `"unscoped"` entry with no
    stated reason is an assertion nobody has had to defend, which is how F34 happened.
    """
    # v0.21.0: `ROUTE_SCOPE` moved to `route_map.py` when `tables.py` was split at the
    # 400-line guard. The guard follows the table rather than the filename.
    # ADR #454: and the NOC plane's table, in `noc_map.py`, which `route_map.py` folds in — the
    # guard follows the table into the file that holds it.
    # ADR #482: and the caller's own account's table, in `account_map.py`, folded in the same way.
    # ADR #510: and the appliance's settings, in `settings_map.py`.
    lines: list[str] = []
    for module in (_account_map, rbac.route_map, _noc_map, _settings_map):
        source = Path(str(module.__file__)).read_text(encoding="utf-8")
        lines += source.split("ROUTE_SCOPE: dict[", 1)[1].split("\n}\n", 1)[0].splitlines()
    entries = [i for i, line in enumerate(lines) if line.strip().endswith(': "unscoped",')]
    # v0.11.0 adds `GET /api/promotion`: a refusal EXPLAINS why the correlator is still what
    # it is, and names no network element. Six now, and the count is asserted exactly so a
    # seventh cannot arrive without this line moving.
    # v0.18.0: 6 -> 7, for `GET /api/correlation` (Part II).
    # v0.19.0: 7 -> 8, for `GET /api/models` — floors, counts and a loss curve, which
    # are arithmetic and tallies of judgements, naming no network element.
    # v0.21.0: 8 -> 10, for `GET /api/organizations` and `GET /api/timezones`. Neither names a
    # network element: one is a row naming a provider, the other a property of the host's own
    # `tzdata`, which is public information about a public database.
    # v0.22.0: 10 -> 21 — the host series, the three notice routes and the seven catalogue
    # routes; each justification is written beside its row in `route_map.py`.
    # v0.25.0: 21 -> 25 — `GET /api/avatars/{uid}` and the three `/api/me/*` profile writes. A
    # person's own photo and name name no network element; the photo read is gated by role instead.
    # v0.26.0: 25 -> 30 — the decider, autonomy's status and kill switch, the search and the judge:
    # statements about models and switches, naming no network element (ADRs #405, #412, #413).
    # ADR #454: 30 -> 42 — twelve NOC routes, custodian-gated rather than scope-gated, each with
    # its reason written beside it in `noc_map.py`. ADR #461: 42 -> 43, the people a `specified`
    # post may name — accounts, not elements. ADR #462: 43 -> 45, an act on a device with a lease
    # and forgetting a pinned host key — gated by the lease and by custody, not by scope.
    # ADRs #465-#467: 45 -> 59 — the five playbook routes (a tree names no element; writing one is
    # gated by the agent grant), the nine agent routes and the MCP door (staff, not elements).
    # ADRs #470, #471: 59 -> 61 — the caller's own NOC grants, and an AI key's models (custody).
    # ADR #482: 61 -> 63 — the caller's own recovery codes and authenticator: an account.
    # ADR #487: 63 -> 65 — finding a local Ollama and trying a model: custody, not scope.
    # ADR #492: 65 -> 66 — running a routine on a case: the case is named in the body, so the route
    # checks it against the caller's scope itself (an out-of-scope case is a 404 like an unknown).
    # ADR #501: 66 -> 67 — an earlier version of a routine: a tree names no element, and the
    # version is read under its own tier and customer as the routine is.
    # ADR #510: 67 -> 69 — starting and polling a Microsoft sign-in for a mailbox: an account at
    # Microsoft, held for the person who started it, naming no network element.
    # ADR #522: 70 -> 62 — one broker's models, autonomy, search and judge, the customers, the
    # host series, the warnings and the people a post may name are scoped now: each told a person
    # limited to some customers about every other customer's network. 62 -> 61, the kill switch,
    # which stops autonomy in the brokers the caller sees.
    # ADR #533: 61 -> 64 — how to write a routine and a draft's check (a tree names no element; a
    # check reads the routines it calls under the caller's own tier and customers), and a person's
    # profile (an account, read under the photo's rule).
    # ADR #535: 64 -> 65 — the OpenAPI schema, the routes' shapes, which name no element.
    # ADR #617: 65 -> 60 — the agents' list, one's page, and waking, pausing and resuming it.
    assert len(entries) == 60, entries
    unjustified = [lines[i].strip() for i in entries if not lines[i - 1].strip().startswith("#")]
    assert not unjustified, (
        "every `unscoped` route must be preceded by a comment saying why it is not scoped:\n  "
        + "\n  ".join(unjustified)
    )


# --- the postures, checked against observed behaviour ------------------------------------

_CONCRETE = {
    "{sid}": "1",
    "{ne_id}": "1",
    "{uid}": "1",
    "{tid}": "1",
    "{aid}": "1",
    # v0.16.3: `DELETE /api/labels/{kind}/{target_id}`. The kind is the NE one, because that is
    # the scoped half of the route — a class and a severity are kinds of trap and are not scoped.
    "{kind}": "ne",
    "{target_id}": "1",
    # v0.21.0: a maintenance window.
    "{wid}": "1",
    # ADR #473: a customer and the contacts, documents and circuits in its book.
    "{customer_id}": "1",
    "{contact_id}": "1",
    "{doc_id}": "1",
    "{circuit_id}": "1",
    "{outage_id}": "1",  # ADR #587
    "{plugin_id}": "1",  # ADR #579
    "{agent_id}": "1",  # ADR #617
}


def _concrete(path: str) -> str:
    for template, value in _CONCRETE.items():
        path = path.replace(template, value)
    return path


async def _seed(store: Store) -> None:
    """Two NEs on different /24s, so a scope policy can include one and exclude the other."""
    async with store.lock:
        for ip in ("10.0.0.1", "192.168.50.1"):
            await store.device_id(ip, BASE)
            ne_id = await store.ne_id(ip, BASE)
            await store.entity_level0(ne_id, ip, BASE)
        await store.commit()


async def _out_of_scope_customer(store: Store, ne_id: int) -> dict[str, int]:
    """A customer whose one element is ``ne_id``, with a contact, a document and a circuit in its
    book (ADR #473) and a plugin (ADR #579), written straight to the store — so a 404 for it is the
    scope's."""
    from netcorenoc.engine.noc import circuits
    from netcorenoc.engine.plugins import official

    circuit = circuits.clean({"designation": "HIDDEN-01", "path": []})
    async with store.lock:
        org = await store.create_organization("Hidden customer", "hidden-customer", BASE)
        await store.set_ne_organization(ne_id, org)
        contact = await store.noc_create_contact(
            org,
            {
                "party": "Hidden",
                "party_kind": "customer",
                "escalation_level": 1,
                "name": "Desk",
                "role": "",
                "email": "",
                "phone": "123",
                "hours": "",
                "notes": "",
            },
            BASE,
            "test",
        )
        doc = await store.noc_create_doc(
            org,
            {
                "name": "a.txt",
                "title": "",
                "category": "other",
                "ext": "txt",
                "mime": "text/plain",
                "size": 1,
                "sha256": "0" * 64,
                "content": b"a",
                "body_text": "a",
                "text_note": "",
            },
            BASE,
            "test",
        )
        circuit_id = await store.noc_put_circuit(
            org, circuit, circuits.search_text(circuit), "manual", BASE, "test"
        )
        down = {"began_at": BASE, "ended_at": None, "follows": False, "counts": True, "less_s": 0.0}
        outage = await store.noc_add_outage(
            org, circuit_id, None, {**down, "reason": "", "note": ""}, BASE, "test"
        )
        plugin = await store.plugin_add(
            org,
            {
                "ref": "plg_0123456789abcdef",
                "place": "communications",
                "handle": "telegram",
                "name": "Hidden",
                "document": official.shipped()["telegram"][0],
                "config": {},
                "tools": {},
                "digest": "0" * 64,
            },
            BASE,
            "test",
        )
        await store.commit()
    assert plugin is not None and outage is not None
    return {
        "customer": org,
        "contact": contact,
        "doc": doc,
        "circuit": circuit_id,
        "outage": outage,
        "plugin": plugin,
    }


async def _out_of_scope_window(store: Store, ne_id: int) -> int:
    """A maintenance window over one element, written straight to the store (v0.21.0).

    Not through the API: `POST /api/maintenance-windows` narrows the target list to what the
    caller may see, which is exactly the property under test — so building the fixture through it
    would produce a window over nothing and the assertion would pass for the wrong reason.
    """
    from netcorenoc.store.maintenance.windows import WindowDraft

    draft = WindowDraft(
        name="somebody else's window",
        description="",
        organization_id=await store.default_organization_id(),
        tz="UTC",
        starts_at=BASE + 3600,
        ends_at=BASE + 7200,
        all_day=False,
        patch_s=0.0,
        ledger_enabled=True,
        visibility="editors",
        owner_ref="user:999",
        owner_role="editor",
        created_by_agent=False,
        needs_confirmation=False,
        status="scheduled",
        idempotency_key=None,
    )
    async with store.lock:
        window_id = await store.create_maintenance_window(draft, BASE)
        await store.set_window_targets(window_id, [ne_id])
        await store.commit()
    return window_id


ADMIN_ONLY = sorted(r for r, p in rbac.ROUTE_SCOPE.items() if p == "admin_only")
UNSCOPED = sorted(r for r, p in rbac.ROUTE_SCOPE.items() if p == "unscoped")
SCOPED = sorted(r for r, p in rbac.ROUTE_SCOPE.items() if p == "scoped")


def test_the_three_postures_are_all_populated() -> None:
    """Guard the guard: a posture with no routes would make its behavioural test vacuous."""
    # v0.8.0: 22 -> 24. The two dataset-retention routes are `admin_only`, and they could not
    # be anything else: the dataset is a scope bypass by construction (captured engine-side,
    # where visibility scoping does not exist), so there is no scoped view of it to build.
    # v0.11.0: 24 -> 25 and 5 -> 6. `POST /api/promotion` is `admin_only` because its capability's
    # minimum role is `admin` — the posture is DERIVED, never asserted independently — and
    # `GET /api/promotion` is `unscoped` for `GET /api/scorer`'s reason: a decision about the
    # correlator's arithmetic names no network element.
    # v0.19.0: 25 -> 26. `POST /api/models/register` is `admin_only` by the same
    # derivation — its capability's minimum role is `admin`.
    # v0.21.0: 26 -> 28. The two `organizations.write` routes — `POST /api/organizations` and
    # `POST /api/entities/{ne_id}/organization` — are `admin_only` by the same derivation, because
    # that capability's minimum role is `admin`. **Note what this does NOT mean**: an organization
    # is attribution and not a security boundary (#366), so the posture is about who may edit
    # inventory structure, never about who may see it.
    # v0.25.0: 28 -> 32. Another person's photo (POST and DELETE) and name, by `users.manage`, and
    # `POST /api/rbac/subject` by `rbac.write` — both capabilities' minimum role is `admin`.
    # v0.26.0: 32 -> 37. Switching the decider, autonomy's settings and its per-act log, and
    # starting and stopping a search — each capability's minimum role is `admin`.
    # v0.30.0: 37 -> 43. The SNMP policy (read, write), the SMTP server (read, write, test) and the
    # API reference — `config.*` and `tokens.manage`, whose minimum role is `admin`.
    # Unreleased: 43 -> 44. Resetting a person's password, by `users.manage` (ADR #453).
    # Unreleased: 44 -> 46. The NOC's custodians and agents, read and named by `secrets.grants`.
    # Unreleased: 46 -> 51. The five playbook routes (ADR #463): a playbook acts on every
    # matching case across every scope, so reading and writing one is `playbooks.*`, admin.
    # ADRs #465-#467: 51 -> 50. The playbook routes leave (`playbooks.*` is editor now, the write
    # gated by the agent grant); hiring, changing, terminating an agent and its key arrive.
    # ADR #477: 50 -> 51. Ending a customer is inventory structure, as creating one is.
    # ADR #482: 51 -> 52. Forgetting a person's authenticator, by `users.manage`.
    # ADR #486: 52 -> 53. The audit log's facets, by `audit.read`, as the log itself.
    # ADR #494: 53 -> 58. Adding, changing and removing a broker, its proxy's token, moving an
    # element between brokers: `brokers.write`, admin.
    # ADR #499: 58 -> 59. Which customers one person serves, by `scope.write`, as the policy.
    # Unreleased: 59 -> 60, a customer renamed in place (ADR #507).
    # Unreleased: 60 -> 61, the refused datagrams by source and reason (ADR #516).
    # Unreleased: 61 -> 64, a broker's own SNMP policy: read, save, follow the Default (ADR #525).
    # ADR #540: 64 -> 69. Availability read, its thresholds and records, a broker's silence alert
    # read and set: `config.*`, admin.
    # ADR #542: 69 -> 71. The hand-over to a standby and the pods' size: `config.write`, admin.
    # ADR #556: 71 -> 72. A check's fix (a backup now, a restore rehearsed): `config.write`, admin.
    # ADR #570: 72 -> 78. The identity provider read, tested and saved, its provisioning token made
    # and dropped (`config.*`), and how an account signs in (`users.manage`): admin.
    # ADR #581: 78 -> 79. The yes to "Do you trust this plugin?": `plugins.trust`, a customer's
    # own admin.
    # ADRs #605, #606: 79 -> 86. How a broker hears its devices — read, saved, one element left
    # out, its syslog read, a message tried, kept and removed: `brokers.write`, admin.
    # ADRs #608, #611: 86 -> 92. A cable by hand, written and taken out: `brokers.write`. How long
    # a customer's cases are kept and its audit rows, `records.manage`: the customer's own admin.
    # ADRs #612, #613: 92 -> 99. A broker's own access — read, added, changed, tried and removed —,
    # its share with the NOC and its collector's token: `config.write`.
    assert len(ADMIN_ONLY) == 99, len(ADMIN_ONLY)
    # v0.18.0: 6 -> 7. `GET /api/correlation` is `unscoped` for `GET /api/scorer`'s reason
    # — counters over the scorer's own decisions are a statement about arithmetic and
    # name no network element (Part II).
    # v0.19.0: 7 -> 8, `GET /api/models`, for the reason above.
    # v0.21.0: 8 -> 10. `GET /api/organizations` is a row naming a provider and the table
    # carries no NE reference; `GET /api/timezones` is a property of the host's own `tzdata`,
    # which is public information about a public database. Both name no network element.
    # v0.22.0: 10 -> 21. `GET /api/resources` is the host's own CPU, memory and disk — no network
    # element. The notice routes are a user's own snoozes of the appliance's own warnings. The
    # seven catalogue routes read and write rules keyed on trap OIDs, which name a trap type and
    # never an element (ADR #385).
    # v0.25.0: 21 -> 25, the four routes named at the justification test above.
    # v0.26.0: 25 -> 30, the five routes named there too.
    # Unreleased: 30 -> 42, the twelve NOC routes below admin (ADRs #454-#458).
    # Unreleased: 42 -> 43, `GET /api/noc/people` (ADR #461).
    # Unreleased: 43 -> 45, `POST /api/noc/exec` and `POST …/hostkey` (ADR #462).
    # Unreleased: 45 -> 59, the playbooks, agents and MCP routes named above (ADRs #465-#467).
    # ADRs #470, #471: 59 -> 61, the two named at the justification test above.
    # ADR #482: 61 -> 63, the two named at the justification test above.
    # ADR #487: 63 -> 65, the two named there too.
    # ADR #492: 65 -> 66, running a routine on a case, named there too.
    # ADR #501: 66 -> 67, an earlier version of a routine, named there too.
    # Unreleased: 67 -> 69, a mailbox signed in with Microsoft — start and poll (ADR #510).
    # ADR #522: 70 -> 61, the nine named at the justification test above, now scoped.
    # ADR #533: 61 -> 64, the three named at the justification test above.
    # ADR #535: 64 -> 65, the schema, named at the justification test above.
    # ADR #573: 65 -> 67. A confirmation at the identity provider, begun and asked after: about the
    # caller's own session, like the rest of `/api/me`.
    # ADR #617: 67 -> 62, the five named at the justification test above, now scoped.
    assert len(UNSCOPED) == 62, UNSCOPED
    # v0.16.0: 12 -> 17. Every one of the five gestures names a network element and every one
    # is below `admin`, so every one is `scoped` — the write perimeter F34 established,
    # widened by exactly the routes this release adds.
    #
    # v0.16.2: 17 -> 18. `POST …/promote` names a situation and its capability is below `admin`,
    # so it is the same perimeter for the same reason (DECISIONS #273).
    #
    # v0.16.3: 18 -> 19. Withdrawing a declaration names the same thing making one names, so it
    # takes the same posture — an out-of-scope NE 404s exactly as it does on the POST
    # (DECISIONS #284).
    #
    # v0.16.5: 19 -> 20. The bulk hand-clear names one situation and its capability,
    # `alarm.clear`, is below `admin` — the same perimeter as the single-alarm form it batches.
    #
    # v0.21.0: 20 -> 29. **All nine maintenance-window routes are scoped**, and it is the
    # strongest scoping in the API rather than the weakest: a window names network elements,
    # so every route resolves the caller's visibility and narrows what it reads, what it
    # writes and what it counts. Six are targeted — they name one window and 404 on one the
    # caller cannot see — and three are collections that narrow silently, because a 404 on an
    # out-of-scope element would confirm that the element exists.
    # v0.22.0: 29 -> 34. The three `/api/activity/*` reads narrow by the caller's visible set
    # (collections), `GET /api/elements/{ne_id}` and `POST /api/alarms/{aid}/outlived/ack` name
    # one element or alarm and 404 on one the caller cannot see (targeted).
    # v0.23.0: 34 -> 38. The two new activity reads and the inventory narrow by the caller's
    # visible set (collections); an element's components 404 on one the caller cannot see.
    # v0.26.0: 38 -> 39. An operator's severity names one situation and 404s on one the caller
    # cannot see (targeted, ADR #412).
    # v0.27.0: 39 -> 40. An answer to a proposal names two situations and 404s on either the
    # caller cannot see (targeted, ADR #428).
    # Unreleased: 40 -> 50. NOC cases (ADRs #459-#461): a case is its situation, worked, and is
    # scoped as the situation is — the queue and the KPIs narrow (collections), and the eight
    # routes naming one case 404 on one the caller cannot see (targeted).
    # ADR #467: 50 -> 52, routing and escalating a case — a case is its situation.
    # ADR #470: 52 -> 53, the NOC's overview (a collection). ADR #473: 53 -> 72, the customers'
    # books — the two lists narrow (collections), and the seventeen routes naming one customer 404
    # on one none of whose elements the caller can see (targeted).
    # ADR #478: 72 -> 73, sending a case's customer update names one case (targeted).
    # ADR #480: 73 -> 74, Start working this names one situation (targeted).
    # ADR #481: 74 -> 77, a customer's email settings, their change and a test message (targeted).
    # ADR #489: 77 -> 78, the merge picker's related situations (scoped as the list it narrows).
    # ADR #496: 78 -> 80, the brokers a person can see (a collection, counted over their own
    # elements) and one broker (targeted: one none of whose elements they see is a 404).
    # ADR #500: 80 -> 82, an email sent from one case and its editor's draft (targeted).
    # ADR #510: 82 -> 84, a customer's mailbox tried and kept (targeted).
    # ADR #515: 84 -> 85, one of a customer's items released to its agents (targeted).
    # ADR #522: 87 -> 95. One broker's models, autonomy, search and judge name a broker (targeted:
    # one the caller cannot see is a 404); the customers, the host series, the warnings and the
    # people a post may name narrow to what the caller sees (collections), and the kill switch
    # stops autonomy in the brokers the caller sees (a collection).
    # ADR #540: 96 -> 97. The metrics are the appliance's totals over every broker, so a scoped
    # principal is given the version alone (a collection: what comes back is the caller's scope's).
    # ADRs #579-#583: 97 -> 110. A customer's plugins, eleven, and their use on a case, two: each
    # names a customer or a case, and one the caller cannot see is a 404 (targeted).
    # ADR #584: 110 -> 111. A case's ticket names its case (targeted).
    # ADR #587: 111 -> 116. A customer's service level and its outages name a customer (targeted).
    # ADRs #594, #595: 116 -> 119. A case's readings, a file on it and its trace (targeted).
    # ADR #602: 119 -> 124. A case's files, the text of one, what changed, one more and one less.
    # ADRs #606, #609: 124 -> 128. What an element, a situation's and a case's devices logged, and
    # whom a case reaches (targeted).
    # ADRs #613, #614: 128 -> 133. The brokers a customer reads through, and whether it does; a
    # circuit as it is and what passed its port (targeted); how many are affected (a collection).
    # ADR #621: 138 -> 139, a case file's sessions, which a case's reader sees.
    assert len(SCOPED) == 139, SCOPED
    assert len(rbac.ROUTE_SCOPE) == len(ADMIN_ONLY) + len(UNSCOPED) + len(SCOPED)


async def _status(client: httpx.AsyncClient, method: str, path: str) -> int:
    if path == "/api/events":
        # The SSE stream never ends; the security dependency raises before streaming, so a
        # timeout means "authorization passed" — the same convention test_rbac.py uses.
        try:
            resp = await asyncio.wait_for(client.get(_concrete(path)), timeout=0.6)
            return resp.status_code
        except TimeoutError, httpx.ReadError:
            return 200
    async with client.stream(method, _concrete(path), json=_BODIES.get((method, path))) as resp:
        return resp.status_code


_PLUGINS = "/api/noc/customers/{customer_id}/plugins"
_BODIES: dict[tuple[str, str], dict[str, Any]] = {
    # ADRs #459-#461: each case act in a shape that passes validation.
    ("POST", "/api/noc/cases/{sid}"): {"title": "guard"},
    ("POST", "/api/noc/cases/{sid}/release"): {"note": ""},
    ("POST", "/api/noc/cases/{sid}/status"): {"status": "pending_customer"},
    ("POST", "/api/noc/cases/{sid}/resolve"): {"cause": "other", "solution": "guard"},
    # ADR #500: an email to someone, in plain text.
    ("POST", "/api/noc/cases/{sid}/email"): {"to": ["noc@example.com"], "text": "guard"},
    # ADR #510: a customer's mailbox, tried and kept — each names one customer (targeted).
    ("POST", "/api/noc/customers/{customer_id}/mail/try"): {
        "to": "noc@example.com",
        "account": {"sender": "noc@example.com", "smtp_host": "smtp.example.com", "password": "x"},
    },
    ("POST", "/api/noc/customers/{customer_id}/mail/account"): {
        "sender": "noc@example.com",
        "smtp_host": "smtp.example.com",
        "password": "x",
    },
    ("POST", "/api/noc/cases/{sid}/feed"): {"body": "guard", "visibility": "all"},
    # ADR #467: routing to the NOC team, and an escalation with its reason.
    ("POST", "/api/noc/cases/{sid}/assign"): {"agent_id": None},
    ("POST", "/api/noc/cases/{sid}/escalate"): {"reason": "guard"},
    # ADR #473: each write to a customer's book in a shape that passes validation.
    ("POST", "/api/noc/customers/{customer_id}"): {"instructions": "guard"},
    # ADR #481: a customer's email settings in a shape that passes validation.
    ("POST", "/api/noc/customers/{customer_id}/mail"): {"recipients": "", "version": 0},
    ("POST", "/api/noc/customers/{customer_id}/memory"): {"memory": "guard"},
    ("POST", "/api/noc/customers/{customer_id}/release"): {
        "kind": "contact",
        "item_id": 1,
        "visible": True,
    },
    ("POST", "/api/noc/customers/{customer_id}/contacts"): {
        "party": "guard",
        "name": "guard",
        "phone": "123",
    },
    ("POST", "/api/noc/customers/{customer_id}/contacts/{contact_id}"): {
        "party": "guard",
        "name": "guard",
        "phone": "123",
    },
    ("POST", "/api/noc/customers/{customer_id}/circuits/import"): {"text": "guard"},
    ("POST", "/api/noc/customers/{customer_id}/circuits"): {"designation": "guard"},
    ("POST", "/api/noc/customers/{customer_id}/circuits/{circuit_id}"): {"designation": "guard"},
    ("POST", "/api/noc/customers/{customer_id}/circuits/{circuit_id}/notes"): {"notes": "guard"},
    ("POST", "/api/noc/customers/{customer_id}/sla"): {"enabled": True},
    ("POST", "/api/noc/customers/{customer_id}/outages"): {"circuit_id": 1},
    ("POST", "/api/noc/customers/{customer_id}/brokers/{broker_id}"): {"on": False},
    ("POST", "/api/noc/customers/{customer_id}/outages/{outage_id}"): {"version": 1},
    # ADRs #579-#583: a customer's plugins, and their use on a case.
    ("POST", _PLUGINS): {"place": "access", "shipped": "rest-api"},
    ("POST", f"{_PLUGINS}/check"): {"document": "plugin: 1"},
    ("POST", f"{_PLUGINS}/{{plugin_id}}"): {"version": 1, "name": "guard"},
    ("POST", f"{_PLUGINS}/{{plugin_id}}/find"): {"field": "chat"},
    ("POST", f"{_PLUGINS}/{{plugin_id}}/trust"): {
        "digest": "0" * 64,
        "tools": "0" * 64,
        "released": [],
    },
    ("POST", f"{_PLUGINS}/{{plugin_id}}/switch"): {"enabled": False},
    ("POST", f"{_PLUGINS}/{{plugin_id}}/again"): {"delivery_id": 1},
    ("POST", "/api/noc/cases/{sid}/plugins"): {"use": "telegram", "action": "send"},
    ("POST", "/api/noc/cases/{sid}/tickets"): {"use": "jira"},
    ("POST", "/api/situations/{sid}/feedback"): {"verdict": "confirm"},
    ("POST", "/api/labels"): {"kind": "ne", "id": 1, "label": "x"},
    # v0.16.0. The five gestures, in shapes that pass validation so the *posture* is what is
    # observed rather than a 422 from the request model.
    ("POST", "/api/situations/{sid}/move"): {
        "alarm_id": 1,
        "to_situation_id": 2,
        "confidence": 0.9,
    },
    ("POST", "/api/situations/{sid}/merge"): {"from_situation_id": 2, "confidence": 0.9},
    ("POST", "/api/situations/{sid}/split"): {"alarm_ids": [1], "confidence": 0.9},
    ("POST", "/api/situations/{sid}/proposal"): {"decision": "reject", "confidence": 0.9},
    ("POST", "/api/situations/{sid}/name"): {"name": "x"},
    ("POST", "/api/alarms/{aid}/clear"): {},
    ("POST", "/api/alarms/clear"): {"situation_id": 1},
    ("POST", "/api/situations/{sid}/promote"): {},
    ("POST", "/api/users"): {"username": "x", "password": "x" * 14, "role": "viewer"},
    ("POST", "/api/users/{uid}/role"): {"role": "viewer"},
    ("POST", "/api/tokens"): {"name": "t", "role": "viewer"},
    ("POST", "/api/config"): {"allowlist": "", "retention_days": 7},
    ("POST", "/api/scorer"): {"w_t": 0.5, "w_a": 0.3, "w_e": 0.2, "tau_s": 60, "threshold": 0.5},
    ("POST", "/api/scorer/preview"): {
        "w_t": 0.5,
        "w_a": 0.3,
        "w_e": 0.2,
        "tau_s": 60,
        "threshold": 0.5,
    },
    ("POST", "/api/scorer/rollback"): {"config_id": 1},
    # v0.21.0. Both name the two seeded elements, so a policy hiding one must change the
    # answer — which for these routes means a smaller count and a smaller window, never an error.
    ("POST", "/api/maintenance-windows"): {
        "name": "guard",
        "tz": "UTC",
        "starts_at": "2030-01-01T10:00:00+00:00",
        "ends_at": "2030-01-01T12:00:00+00:00",
        "targets": [1, 2],
        "rules": [],
    },
    ("POST", "/api/maintenance-windows/preview"): {
        "name": "guard",
        "tz": "UTC",
        "starts_at": "2030-01-01T10:00:00+00:00",
        "ends_at": "2030-01-01T12:00:00+00:00",
        "targets": [1, 2],
        "rules": [],
    },
    ("POST", "/api/rbac"): {"clear": True},
    ("POST", "/api/scope"): {"clear": True},
    # v0.26.0 (ADRs #405, #412, #413).
    ("POST", "/api/decider"): {"mode": "shipped", "reason": "declaration test"},
    ("POST", "/api/autonomy"): {"reason": "declaration test"},
    ("POST", "/api/situations/{sid}/severity"): {"severity": "major"},
    ("POST", "/api/search"): {"trials": 2, "max_rounds": 20, "minutes": 1},
}


@pytest.mark.parametrize("route", ADMIN_ONLY, ids=lambda r: f"{r[0]} {r[1]}")
async def test_admin_only_routes_are_403_for_viewer_and_editor(
    store: Store, route: tuple[str, str]
) -> None:
    """`admin_only` claims the question does not arise because only admins get here."""
    _engine, _queue, app = await authutil.make_env(store)
    method, path = route
    for role in ("viewer", "editor"):
        client = await authutil.client_as(app, role)
        try:
            assert await _status(client, method, path) == 403, (role, method, path)
        finally:
            await client.aclose()


@pytest.mark.parametrize("route", UNSCOPED, ids=lambda r: f"{r[0]} {r[1]}")
async def test_unscoped_routes_answer_a_scoped_caller_identically(
    store: Store, route: tuple[str, str]
) -> None:
    """`unscoped` claims the caller's scope does not reach the response. So: run the request
    twice as the same role, once under a policy that hides half the estate and once under none,
    and require the same status and the same body."""
    _engine, _queue, app = await authutil.make_env(store)
    await _seed(store)
    method, path = route
    seen: list[tuple[int, bytes]] = []
    for document in (NARROW, None):
        await activate_scope(store, document)
        client = await authutil.client_as(app, "editor")
        try:
            resp = await client.request(method, _concrete(path), json=_BODIES.get(route))
            seen.append((resp.status_code, resp.content))
        finally:
            await client.aclose()
    assert seen[0] == seen[1], f"{method} {path} is declared unscoped but the scope reached it"


#: ADR #522: the reads that name their broker in the query rather than the path.
BROKER_QUERY_ROUTES = [
    ("GET", "/api/decider"),
    ("GET", "/api/autonomy"),
    ("GET", "/api/search"),
    ("GET", "/api/judge"),
]
SCOPED_TARGETED = [
    ("GET", "/api/situations/{sid}"),
    # ADR #489: the merge picker names its situation, so an out-of-scope one is a 404.
    ("GET", "/api/situations/{sid}/related"),
    ("GET", "/api/entities/{ne_id}"),
    ("POST", "/api/situations/{sid}/feedback"),
    ("POST", "/api/labels"),
    # v0.16.3: withdrawing one is targeted for the same reason making one is.
    ("DELETE", "/api/labels/{kind}/{target_id}"),
    ("POST", "/api/situations/{sid}/close"),
    # v0.16.0: all five gestures name a resource, so all five are the targeted form — an
    # out-of-scope target takes the same 404 a nonexistent one does. `move` and `merge` name
    # **two** situations and check both, which is why they cannot be one route (DECISIONS #255).
    ("POST", "/api/situations/{sid}/move"),
    ("POST", "/api/situations/{sid}/merge"),
    ("POST", "/api/situations/{sid}/split"),
    # v0.27.0 (ADR #428): an answer to a proposal names the proposal and the situation it would
    # join, and checks both — the merge's shape.
    ("POST", "/api/situations/{sid}/proposal"),
    ("POST", "/api/situations/{sid}/name"),
    ("POST", "/api/alarms/{aid}/clear"),
    # v0.21.0: a maintenance window names network elements, so naming one the caller cannot see
    # is indistinguishable from naming one that does not exist — the same 404, the same body.
    # **The create and the preview are NOT here** and that is deliberate: they name elements in a
    # BODY and answer by narrowing rather than by refusing, because a 404 on an out-of-scope
    # element would confirm that the element exists. They are collections below.
    ("GET", "/api/maintenance-windows/{wid}"),
    ("POST", "/api/maintenance-windows/{wid}"),
    ("POST", "/api/maintenance-windows/{wid}/confirm"),
    ("POST", "/api/maintenance-windows/{wid}/cancel"),
    ("POST", "/api/maintenance-windows/{wid}/end"),
    ("POST", "/api/maintenance-windows/{wid}/extend"),
    # v0.16.5: the bulk clear names its situation in the BODY and not in the path, which is the
    # same shape `POST /api/labels` above already has — a route with no path parameter that is
    # nonetheless targeted, because it acts on one named resource and must 404 on one the caller
    # cannot see. The target is in the body precisely so the route cannot become an existence
    # oracle: the server derives its whole working set from that situation's visible members
    # rather than from a list of ids a caller could probe with (DECISIONS #301).
    ("POST", "/api/alarms/clear"),
    # v0.16.2: the bare promotion names one situation, so it is targeted for the same reason.
    ("POST", "/api/situations/{sid}/promote"),
    # v0.22.0: the element panel and the "outlived a window" acknowledgement name one element or
    # one alarm, so an out-of-scope one takes the same 404 a nonexistent one does.
    ("GET", "/api/elements/{ne_id}"),
    ("POST", "/api/alarms/{aid}/outlived/ack"),
    # v0.23.0: one element's learned components, opened from the Entities screen (#395).
    ("GET", "/api/elements/{ne_id}/components"),
    # v0.26.0: an operator's severity names one situation (ADR #412).
    ("POST", "/api/situations/{sid}/severity"),
    # ADRs #459-#461: a case is its situation, worked; naming one the caller cannot see is the
    # same 404 as naming one that does not exist.
    ("GET", "/api/noc/cases/{sid}"),
    ("POST", "/api/noc/cases/{sid}"),
    ("POST", "/api/noc/cases/{sid}/take"),
    ("POST", "/api/noc/cases/{sid}/release"),
    ("POST", "/api/noc/cases/{sid}/status"),
    ("POST", "/api/noc/cases/{sid}/resolve"),
    ("GET", "/api/noc/cases/{sid}/feed"),
    ("POST", "/api/noc/cases/{sid}/feed"),
    # ADR #478: sending the customer update names one case.
    ("POST", "/api/noc/cases/{sid}/customer-update"),
    # ADR #500: an email written from one case, and what its editor opens with.
    ("POST", "/api/noc/cases/{sid}/email"),
    ("GET", "/api/noc/cases/{sid}/email/draft"),
    # ADR #518: who a post may mention names its case.
    ("GET", "/api/noc/cases/{sid}/mentionable"),
    # ADR #480: Start working this names one situation, whose case it opens.
    ("POST", "/api/noc/cases/{sid}/open"),
    # ADR #467: routing and escalating one case — the same 404 for one the caller cannot see.
    ("POST", "/api/noc/cases/{sid}/assign"),
    ("POST", "/api/noc/cases/{sid}/escalate"),
    # ADR #583: what a case's customer's plugins can do, and their use on it.
    ("GET", "/api/noc/cases/{sid}/plugins"),
    ("POST", "/api/noc/cases/{sid}/plugins"),
    # ADR #584: its ticket in its customer's own desk.
    ("POST", "/api/noc/cases/{sid}/tickets"),
    # ADRs #594, #595: what a check brought to one case.
    ("GET", "/api/noc/cases/{sid}/files/{file_id}"),
    ("GET", "/api/noc/cases/{sid}/files/{file_id}/trace"),
    ("GET", "/api/noc/cases/{sid}/files/{file_id}/sessions"),
    ("GET", "/api/noc/cases/{sid}/readings"),
    # ADR #606: what the devices of one element, situation or case logged.
    ("GET", "/api/noc/cases/{sid}/log"),
    # ADR #609: the circuits its faults reach.
    ("GET", "/api/noc/cases/{sid}/impact"),
    ("GET", "/api/elements/{ne_id}/syslog"),
    ("GET", "/api/situations/{sid}/syslog"),
    # ADR #602: a case's files, read, compared, attached and taken out.
    ("GET", "/api/noc/cases/{sid}/files"),
    ("POST", "/api/noc/cases/{sid}/files"),
    ("GET", "/api/noc/cases/{sid}/files/{file_id}/text"),
    ("GET", "/api/noc/cases/{sid}/files/{file_id}/changes"),
    ("POST", "/api/noc/cases/{sid}/files/{file_id}/remove"),
    # ADR #473: every route naming one customer — its book, a contact, a document, a circuit —
    # 404s on a customer none of whose elements the caller can see, as on one that does not exist.
    # Ending one (ADR #477) is an admin's act, `admin_only`, and so not in this list.
    *[
        (m, p)
        for (m, p), posture in rbac.ROUTE_SCOPE.items()
        if p.startswith("/api/noc/customers/{customer_id}") and posture == "scoped"
    ],
    # ADR #496: a broker none of whose elements the caller can see is the 404 of one that does not
    # exist.
    ("GET", "/api/brokers/{broker_id}"),
    # ADR #522: one broker's models, autonomy, search and judge — named by `?broker_id=`.
    *BROKER_QUERY_ROUTES,
]
ATTACHES = {
    ("POST", "/api/noc/customers/{customer_id}/docs"),
    ("POST", "/api/noc/cases/{sid}/files"),
}
#: ADR #617: acts on an agent, which every scope may name and only who sees all it serves may do.
SCOPED_ACTS = [
    ("POST", f"/api/noc/agents/{{agent_id}}/{act}") for act in ("invoke", "pause", "resume")
]
SCOPED_COLLECTION = [r for r in SCOPED if r not in SCOPED_TARGETED + SCOPED_ACTS]


def test_the_scoped_split_covers_every_scoped_route() -> None:
    assert sorted(SCOPED_TARGETED + SCOPED_ACTS + SCOPED_COLLECTION) == SCOPED


async def _an_agent_with_every_case(store: Store) -> int:
    """ADR #617: an agent that serves every customer and has a case of each scope."""
    await _open_every_situation(store)
    job = {"name": "Everyone's", "role": "engineer", "adapter": "external"}
    async with store.lock:
        agent = await store.noc_create_agent(job, BASE, "test")
        for row in await store.list_situations(None, 100, None):
            await store.noc_case_assign(int(row["id"]), agent, BASE)
        await store.commit()
    return agent


@pytest.mark.parametrize("route", SCOPED_ACTS, ids=lambda r: f"{r[0]} {r[1]}")
async def test_scoped_acts_are_refused_to_who_sees_only_a_part(
    store: Store, route: tuple[str, str]
) -> None:
    """`scoped`, act form: the same act, on the same agent, is done for a caller who sees every
    customer it serves and refused to one who sees some."""
    engine, queue, app = await authutil.make_env(store)
    await _out_of_scope_ids(store, engine, queue)
    path = route[1].replace("{agent_id}", str(await _an_agent_with_every_case(store)))
    answers = []
    for document in (NARROW, None):
        await activate_scope(store, document)
        client = await authutil.client_as(app, "editor")
        try:
            answers.append((await client.request(route[0], path, json={})).status_code)
        finally:
            await client.aclose()
    # 409 is the agent's own answer: nothing to resume, no run to begin. The scope let it by.
    assert answers[0] == 403 and answers[1] in (200, 409), (path, answers)


@pytest.mark.parametrize("route", SCOPED_TARGETED, ids=lambda r: f"{r[0]} {r[1]}")
async def test_scoped_routes_404_an_out_of_scope_target(
    store: Store, route: tuple[str, str]
) -> None:
    """`scoped`, targeted form: naming a resource the caller cannot see is indistinguishable
    from naming one that does not exist — same status, same body (DECISIONS #60, #65)."""
    engine, queue, app = await authutil.make_env(store)
    await _seed(store)
    out_of_scope_ne = await _out_of_scope_ids(store, engine, queue)
    if route[1].startswith("/api/noc/cases"):
        await _open_every_situation(store)  # so the case exists and the 404 is the scope's
        file_id = await _a_file_on(store, out_of_scope_ne["situation"])
    else:
        file_id = 0
    book = await _out_of_scope_customer(store, out_of_scope_ne["ne"])
    await activate_scope(store, NARROW)
    method, path = route
    body = dict(_BODIES.get(route) or {})
    if path == "/api/labels":
        body = {"kind": "ne", "id": out_of_scope_ne["ne"], "label": "x"}
    if path == "/api/situations/{sid}/move":
        body = {
            "alarm_id": out_of_scope_ne["alarm"],
            "to_situation_id": out_of_scope_ne["situation"],
            "confidence": 0.9,
        }
    if path == "/api/situations/{sid}/split":
        body = {"alarm_ids": [out_of_scope_ne["alarm"]], "confidence": 0.9}
    if path == "/api/situations/{sid}/merge":
        body = {"from_situation_id": out_of_scope_ne["situation"], "confidence": 0.9}
    if path == "/api/alarms/clear":
        body = {"situation_id": out_of_scope_ne["situation"]}
    # v0.21.0: a maintenance window over the element this caller cannot see. Created directly
    # rather than through the API, because the API would narrow it to the caller's own scope —
    # which is the right behaviour and the wrong fixture for a test about reading someone
    # else's window.
    window_id = await _out_of_scope_window(store, out_of_scope_ne["ne"])
    if path.startswith("/api/maintenance-windows/{wid}") and method == "POST":
        body = body or {
            "name": "guard",
            "tz": "UTC",
            "starts_at": "2030-01-01T10:00:00+00:00",
            "ends_at": "2030-01-01T12:00:00+00:00",
            "targets": [out_of_scope_ne["ne"]],
            "rules": [],
        }
    if path.endswith("/extend"):
        body = {"ends_at": "2030-01-01T14:00:00+00:00"}
    if path.endswith(("/confirm", "/cancel", "/end")):
        body = {}
    concrete = (
        path.replace("{sid}", str(out_of_scope_ne["situation"]))
        .replace("{ne_id}", str(out_of_scope_ne["ne"]))
        .replace("{aid}", str(out_of_scope_ne["alarm"]))
        .replace("{kind}", "ne")
        .replace("{target_id}", str(out_of_scope_ne["ne"]))
        .replace("{wid}", str(window_id))
        .replace("{customer_id}", str(book["customer"]))
        .replace("{contact_id}", str(book["contact"]))
        .replace("{doc_id}", str(book["doc"]))
        .replace("{circuit_id}", str(book["circuit"]))
        .replace("{outage_id}", str(book["outage"]))
        .replace("{plugin_id}", str(book["plugin"]))
        .replace("{broker_id}", str(out_of_scope_ne["broker"]))
        .replace("{file_id}", str(file_id))
        .replace("{port_id}", "1")
    )
    if route in ATTACHES:
        concrete += "?name=guard.txt"  # the file's name is a required query parameter
    if route in BROKER_QUERY_ROUTES:
        concrete += f"?broker_id={out_of_scope_ne['broker']}"
    client = await authutil.client_as(app, "editor")
    try:
        resp = await client.request(method, concrete, json=body or None)
        assert resp.status_code == 404, (method, concrete, resp.status_code, resp.text)
    finally:
        await client.aclose()


@pytest.mark.parametrize("route", SCOPED_COLLECTION, ids=lambda r: f"{r[0]} {r[1]}")
async def test_scoped_collection_routes_answer_differently_under_a_policy(
    store: Store, route: tuple[str, str]
) -> None:
    """`scoped`, collection form: the response is a function of the caller's visible set, so a
    policy that hides half the estate must change what comes back."""
    method, path = route
    # ADR #522: the appliance's warnings are an unrestricted reader's, so there must be one.
    if path == "/api/notices":
        engine, queue, app = await authutil.make_env(
            store, warnings=lambda: ["A warning about the appliance itself."]
        )
    else:
        engine, queue, app = await authutil.make_env(store)
    hidden_ids = await _out_of_scope_ids(store, engine, queue)
    if path.startswith(("/api/noc/cases", "/api/noc/overview")):
        await _open_every_situation(store)
    if path == "/api/me/mentions":
        await _mention_on_every_case(store)
    if path.startswith("/api/noc/agents"):
        await _an_agent_with_every_case(store)
    if path.startswith(("/api/noc/customers", "/api/noc/circuits")):
        # ADR #473: a customer whose one element is on the hidden /24, with a circuit.
        await _out_of_scope_customer(store, hidden_ids["ne"])
    if path == "/api/noc/cases/kpis":
        # ADR #470: the KPIs are a lead's; the editor is named one, so the scope is what differs.
        async with store.lock:
            editor = await store.get_user_by_name(authutil.ROLE_USER["editor"])
            assert editor is not None
            await store.noc_set_grant(f"user:{editor['id']}", "lead", True, 0.0, "test")
            await store.commit()
    if path.startswith("/api/activity/"):
        # v0.22.0: these read a window ending NOW, and the fixture's traffic is from 2023 — so
        # both answers were empty and differed only in their `from`/`to`, which moved between the
        # two calls. The X5 injection (drop the scope) stayed green on exactly that. So: traffic
        # inside the window, and the clock fields removed before comparing.
        await util.drive(
            engine,
            queue,
            [
                # A fresh instance, so each is a RAISE — the fixture already raised these traps,
                # and a repeat moves `last_seen` without leaving a mark in the window.
                util.event(device="192.168.50.1", trap_oid=util.CIENA_TRAP, instance="now"),
                util.event(device="10.0.0.1", trap_oid=util.HUAWEI_TRAP, instance="now"),
            ],
        )
    narrow: dict[str, Any] = NARROW
    if path == "/api/noc/people":
        # ADR #522: a person who shares no customer with the caller — the viewer, limited to the
        # hidden customer's element — is not listed to them; with no policy, everyone is.
        await _out_of_scope_customer(store, hidden_ids["ne"])
        async with store.lock:
            viewer = await store.get_user_by_name(authutil.ROLE_USER["viewer"])
            assert viewer is not None
        narrow = {
            "version": 1,
            "roles": {"editor": ["10.0.0.0/8"]},
            "principals": {f"user:{viewer['id']}": ["192.168.50.0/24"]},
        }
    seen: list[bytes] = []
    for document in (None, narrow):
        if path == "/api/autonomy/stop":
            # ADR #522: autonomy on in every broker before each press, the hidden one included —
            # so what one press stops is the scope's answer, not the previous press's.
            async with store.lock:
                for broker in await store.brokers():
                    on = {"grouping": 1, "naming": 0, "closing": 0, "severity": 0}
                    await store.set_autonomy(on, "test", BASE, "test", int(broker["id"]))
                await store.commit()
        await activate_scope(store, document)
        client = await authutil.client_as(app, "editor")
        try:
            seen.append(_without_clock(await _first_payload(app, client, method, path)))
        finally:
            await client.aclose()
    assert seen[0] != seen[1], f"{method} {path} is declared scoped but the policy changed nothing"


def _without_clock(body: bytes) -> bytes:
    """A JSON object's body minus `from`/`to`, which are the wall clock and not the answer. A case
    list or the case KPIs reduce to what they count — their clocks run between the two reads."""
    try:
        parsed = json.loads(body)
    except ValueError:
        return body
    if isinstance(parsed, dict) and "counts" in parsed and ("cases" in parsed or "take" in parsed):
        kept = {
            "counts": parsed["counts"],
            "cases": [c["id"] for c in parsed.get("cases", [])],
            "cycles": parsed.get("cycles"),
        }
        return json.dumps(kept, sort_keys=True).encode()
    if isinstance(parsed, dict) and "states" in parsed and "takes" in parsed:
        # The NOC overview (ADR #470) reduced to what it counts: its `now` moves between reads.
        return json.dumps({k: v for k, v in parsed.items() if k != "now"}, sort_keys=True).encode()
    if isinstance(parsed, dict) and {"from", "to"} <= set(parsed):
        parsed = {k: v for k, v in parsed.items() if k not in ("from", "to")}
        return json.dumps(parsed, sort_keys=True).encode()
    return body


async def _first_payload(app: object, client: httpx.AsyncClient, method: str, path: str) -> bytes:
    """The response body, or — for the SSE stream — its first `data:` frame."""
    if path != "/api/events":
        # v0.21.0: two of the scoped collections are POSTs with a required body. `_BODIES` is
        # where every such body already lives, so this reads it rather than growing a second
        # table beside it.
        resp = await client.request(method, _concrete(path), json=_BODIES.get((method, path)))
        assert resp.status_code == 200, (path, resp.status_code, resp.text)
        return resp.content
    cookie = client.cookies.get(auth.COOKIE_NAME)
    assert cookie is not None
    return await _first_sse_update(app, cookie)


class _StopSSEError(Exception):
    """Break out of the infinite SSE generator once the first update is captured."""


async def _first_sse_update(app: object, cookie: str) -> bytes:
    """The stream's first `data:` payload, driving the ASGI app directly.

    httpx's ASGITransport cannot deliver partial bodies of an infinite response, so the app is
    driven by hand — the same technique `test_governance.py::_sse_updates` and
    `test_shaping.py::test_sse_stream_graph_is_shaped_for_viewer` already use.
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
    captured: list[bytes] = []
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
                    captured.append(line[6:].encode())
                    raise _StopSSEError

    with contextlib.suppress(_StopSSEError, TimeoutError):
        await asyncio.wait_for(app(scope_env, receive, send), timeout=15.0)  # type: ignore[operator]
    assert captured, "no SSE update frame arrived"
    return captured[0]


async def _open_every_situation(store: Store) -> None:
    """Every live situation opened as an operator opens one, its case in the queue (ADR #459)."""
    from netcorenoc.engine.noc import case_loop

    async with store.lock:
        for row in await store.list_situations(None, 100, None):
            await store.promote_situation(int(row["id"]), BASE + 10, "promote")
            await store.noc_case_open(int(row["id"]), BASE + 10)  # ADR #480: the button
        await store.commit()
    await case_loop.tick(store)


async def _a_file_on(store: Store, sid: int) -> int:
    """ADR #595: a trace on that case, so that the 404 is the scope's and not an absent file's."""
    found = casefiles.of("span.sor", sor())
    author = {"ref": "user:0", "name": "guard", "kind": "person", "role": "admin"}
    async with store.lock:
        post = await store.noc_post(sid, author, visibility="all", kind="event", body="x", now=BASE)
        file_id = await store.noc_add_case_file(sid, post, found, BASE)
        await store.commit()
    return file_id


async def _mention_on_every_case(store: Store) -> None:
    """ADR #518: the editor mentioned on every case's feed — the hidden one's included, which a
    policy must take out of the list. Now: the bell drops a mention after 14 days (ADR #589)."""
    now = time.time()
    await _open_every_situation(store)
    async with store.lock:
        editor = await store.get_user_by_name(authutil.ROLE_USER["editor"])
        assert editor is not None
        author = {"ref": "user:0", "name": "guard", "kind": "person", "role": "admin"}
        for case in await store.noc_cases(statuses=None):
            sid = int(case["situation_id"])
            post = await store.noc_post(
                sid, author, visibility="all", kind="post", body="@[e](user:1)", now=now
            )
            await store.noc_notify(
                int(editor["id"]),
                situation_id=sid,
                post_id=post,
                actor="guard",
                text="x",
                now=now,
            )
        await store.commit()


async def _out_of_scope_ids(store: Store, engine: Any, queue: Any) -> dict[str, int]:
    """An estate with a situation whose only member sits on the out-of-scope 192.168.50.0/24 — in a
    broker of its own (ADR #494), so a broker the caller cannot see is one more hidden target."""
    import util

    async with store.lock:
        hidden_broker = await store.create_broker(
            name="Hidden",
            slug="hidden",
            organization_id=1,
            description="",
            intake="cidr",
            udp_port=None,
            networks="192.168.50.0/24",
            token_hash=None,
            token_hint=None,
            actor="test",
            now=BASE,
        )
        await engine.load_scorer_config()  # the reload point: the range routes from here on
        await store.commit()
    await util.drive(
        engine,
        queue,
        [
            util.event(device="192.168.50.1", trap_oid=util.CIENA_TRAP, ts=BASE + 1),
            util.event(device="192.168.50.1", trap_oid=util.HUAWEI_TRAP, ts=BASE + 2),
            util.event(device="10.0.0.1", trap_oid=util.CIENA_TRAP, ts=BASE + 3),
        ],
    )
    async with store.lock:
        nes = {str(row["ip"]): int(row["id"]) for row in await store.list_ne()}
        situations = await store.list_situations(None, 100, None)
        members = await store.situation_member_nes([int(s["id"]) for s in situations])
        devices = {str(row["ip"]): int(row["id"]) for row in await store.list_ne_for_scope()}
    hidden_ne = nes["192.168.50.1"]
    hidden_situation = next(
        int(s["id"])
        for s in situations
        if members.get(int(s["id"])) and set(members[int(s["id"])]) == {hidden_ne}
    )
    async with store.lock:
        hidden_members = await store.situation_member_ids(hidden_situation)
    return {
        "ne": hidden_ne,
        "situation": hidden_situation,
        "device": devices.get("192.168.50.1", hidden_ne),
        # v0.16.0: `POST /api/alarms/{aid}/clear` names an alarm rather than a situation, so the
        # out-of-scope estate has to hand back one of those too.
        "alarm": hidden_members[0],
        "broker": hidden_broker,
    }

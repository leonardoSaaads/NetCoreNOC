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
from netcorenoc.api.web.modules import UI_MODULES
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

_VENDOR_ASSETS = (
    "vendor/preact-10.29.8.module.js",
    "vendor/htm-3.1.1.module.js",
)

STATIC_ASSETS = {
    **dict.fromkeys(UI_MODULES, "application/javascript"),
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
    # ADR #573: where a window at the identity provider ends; it closes itself.
    "sso-done.html": "text/html; charset=utf-8",
    "sso-done.js": "application/javascript",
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

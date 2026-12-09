"""The OpenAPI schema: `GET /api/openapi.json` for code generators and `GET /api/reference` for the
API reference on Service tokens (v0.30.0).

Both serve the same document — every operation carrying its summary, group, capability and scope
posture (`api/core/reference.py`). The reference asks for `tokens.manage`, because the screen it
feeds is the token screen.

**ADR #535: the schema asks for an identity.** It was served at `/openapi.json` to anyone, a map of
every route for a caller the appliance does not know (the ROADMAP's F41 item). It is now served at
`/api/openapi.json` to any signed-in person or token (`self.read`): the routes are no secret to
someone who may call them, and a generator holds the token its client will use. Three things keep
earlier callers working — `/openapi.json` answers 308 to the new address, so a script that sends its
token keeps its URL; the console's link opens the new one with the session; and
`netcorenoc openapi` writes the same document with no appliance and no token
(`api.app.openapi_document`). Agents and the MCP endpoint read `app.openapi()` in the process, never
over HTTP, and are not affected.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import RedirectResponse

from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes

#: Where the schema is served (ADR #535); `/openapi.json` redirects here.
SCHEMA_PATH = "/api/openapi.json"


def redirect_schema(app: FastAPI) -> None:
    """`/openapi.json` answers 308 to `SCHEMA_PATH`, and serves nothing else.

    Registered first, where FastAPI registered its own schema route, and in the same shape — a
    Starlette `Route` carrying GET and HEAD — so the route order and the shapes the declaration gate
    knows are unchanged (`tests/api/core/test_declaration.py`). It is the one `add_route` in the
    package.
    """

    async def moved(_request: Request) -> Response:
        return RedirectResponse(SCHEMA_PATH, status_code=308)

    app.add_route("/openapi.json", moved, methods=["GET"], include_in_schema=False)


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the API reference and the schema routes on `app`."""
    route = DeclaredRoutes(app)

    @route.get("/api/reference", dependencies=ctx.guarded)
    async def api_reference() -> dict[str, Any]:
        """The schema FastAPI builds once and caches; nothing here is per request."""
        return app.openapi()

    @route.get(SCHEMA_PATH, dependencies=ctx.guarded)
    async def openapi_schema() -> dict[str, Any]:
        """The OpenAPI schema, for code generators: any signed-in person or token may read it."""
        return app.openapi()

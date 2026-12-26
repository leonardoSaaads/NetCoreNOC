"""SCIM 2.0's door: `/api/scim/v2` (ADR #572; RFC 7644).

The identity provider creates, changes and switches off people here, and pushes their groups, as
they change there — so someone who leaves the company is signed out within the provider's cycle,
not at their next sign-in. The routes are in `rbac.PUBLIC_ROUTES` because no person or service
account calls them: **the provisioning token is the caller's identity**. What keeps that safe:

* **The token does one thing.** Only its SHA-256 is kept, compared in constant time; it opens no
  other route, and no other token opens these. Failed ones have a small bucket of their own.
* **It cannot reach an account with a password** (`scim_people.py`) — nor give a role: roles come
  from the groups an *administrator here* listed, so a provider that is taken over can move people
  between those and nothing else.

Bodies are read here and not by FastAPI, because a refusal must be SCIM's: its shape, its content
type and its `scimType`, which the clients read. A handler raises `ScimError`; `app.py` answers it.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from netcorenoc.api.access import scim_people as people
from netcorenoc.api.access.sso_people import By
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.core.perimeter import RateLimiter, _client_ip
from netcorenoc.crosscutting.sso import scim, scim_docs
from netcorenoc.crosscutting.sso.config import SCIM_PATH
from netcorenoc.crosscutting.sso.scim import ScimError

log = logging.getLogger("netcorenoc")

MEDIA_TYPE = "application/scim+json"
#: Per client address. Microsoft Entra asks for at least 25 requests a second.
CAPACITY, REFILL = 200.0, 50.0
#: Per client address, failed tokens only: ten, then one every five seconds.
FAILURE_CAPACITY, FAILURE_REFILL = 10.0, 0.2
DEFAULT_COUNT = 100


def answer(body: dict[str, Any] | None, status: int = 200, location: str = "") -> Response:
    if body is None:
        return Response(status_code=status)
    headers = {"Location": location} if location else None
    return JSONResponse(body, status_code=status, media_type=MEDIA_TYPE, headers=headers)


async def refused(_request: Request, error: ScimError) -> Response:
    """`app.py`'s handler for :class:`ScimError`."""
    out = answer(scim.error_body(error), error.status)
    if error.status == 401:
        out.headers["WWW-Authenticate"] = "Bearer"
    if error.status == 429:
        out.headers["Retry-After"] = "5"
    return out


async def _body(request: Request) -> Any:
    try:
        return json.loads(await request.body())
    except (ValueError, RecursionError) as exc:
        raise ScimError(400, "the body is not JSON", "invalidSyntax") from exc


def _number(request: Request, name: str, default: int, low: int, high: int) -> int:
    """`startIndex` or `count`: a value outside its range is its nearest end (RFC 7644 §3.4.2.4)."""
    given = request.query_params.get(name)
    if given is None:
        return default
    try:
        return min(max(int(given), low), high)
    except ValueError as exc:
        raise ScimError(400, f"{name} is a number", "invalidValue") from exc


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the SCIM routes on `app`."""
    store, write_txn = ctx.store, ctx.write_txn
    route = DeclaredRoutes(app)
    requests = RateLimiter(CAPACITY, REFILL)
    failures = RateLimiter(FAILURE_CAPACITY, FAILURE_REFILL)

    async def admitted(request: Request) -> str:
        """The base address of this service, for a caller with the token; else 401."""
        client, now = _client_ip(request), time.monotonic()
        if failures.spent(client, now) or not requests.allow(client, now):
            raise ScimError(429, "too many requests; try again later")
        async with store.reading():
            config = await store.sso_config()
        header = request.headers.get("authorization", "")
        given = header[7:].strip() if header[:7].lower() == "bearer " else ""
        digest = hashlib.sha256(given[:512].encode()).hexdigest()
        if not config.scim_hash or not hmac.compare_digest(digest, config.scim_hash):
            failures.allow(client, now)
            log.warning("provisioning: unknown token from %s", client)
            raise ScimError(401, "unknown provisioning token")
        return config.public_url.rstrip("/") + SCIM_PATH

    def shown(request: Request, resource: dict[str, Any]) -> dict[str, Any]:
        query = request.query_params
        only, without = query.get("attributes", ""), query.get("excludedAttributes", "")
        return scim.project(resource, only, without)

    def by(request: Request) -> By:
        return By(request, people.ACTOR)

    def listed(request: Request, found: tuple[int, list[Any]], start: int) -> Response:
        total, resources = found
        return answer(scim.listing([shown(request, r) for r in resources], total, start))

    def window(request: Request) -> tuple[str | None, int, int]:
        return (
            request.query_params.get("filter"),
            _number(request, "startIndex", 1, 1, 10**9),
            _number(request, "count", DEFAULT_COUNT, 0, scim.MAX_RESULTS),
        )

    # -- what this service is ----------------------------------------------------------------------

    @route.get("/api/scim/v2/ServiceProviderConfig")
    async def service_provider(request: Request) -> Response:
        return answer(scim_docs.service_provider(await admitted(request)))

    @route.get("/api/scim/v2/ResourceTypes")
    async def resource_types(request: Request) -> Response:
        kinds = scim_docs.resource_types(await admitted(request))
        return answer(scim.listing(kinds, len(kinds), 1))

    @route.get("/api/scim/v2/Schemas")
    async def schemas(request: Request) -> Response:
        found = scim_docs.schemas(await admitted(request))
        return answer(scim.listing(found, len(found), 1))

    # -- people ------------------------------------------------------------------------------------

    async def _user(request: Request, uid: str, base: str, status: int = 200) -> Response:
        [resource] = await people.show_users(ctx, [await people.find_user(ctx, uid)], base)
        where = str(resource["meta"]["location"]) if status == 201 else ""
        return answer(shown(request, resource), status, where)

    @route.get("/api/scim/v2/Users")
    async def list_users(request: Request) -> Response:
        base = await admitted(request)
        condition, start, count = window(request)
        async with store.reading():
            found = await people.list_users(ctx, condition, start, count, base)
        return listed(request, found, start)

    @route.get("/api/scim/v2/Users/{uid}")
    async def read_user(uid: str, request: Request) -> Response:
        base = await admitted(request)
        async with store.reading():
            return await _user(request, uid, base)

    @route.post("/api/scim/v2/Users")
    async def create_user(request: Request) -> Response:
        base = await admitted(request)
        data = scim.user_from(await _body(request))
        async with write_txn():
            uid = await people.create_user(ctx, by(request), data)
            return await _user(request, str(uid), base, 201)

    @route.put("/api/scim/v2/Users/{uid}")
    async def replace_user(uid: str, request: Request) -> Response:
        base, body = await admitted(request), await _body(request)
        async with write_txn():
            person = await people.find_user(ctx, uid)
            after = scim.user_from(body, active=bool(person["active"]))
            await people.update_user(ctx, by(request), person, after)
            return await _user(request, uid, base)

    @route.patch("/api/scim/v2/Users/{uid}")
    async def change_user(uid: str, request: Request) -> Response:
        base, body = await admitted(request), await _body(request)
        async with write_txn():
            person = await people.find_user(ctx, uid)
            after = scim.patched_user(people.as_data(person), body)
            await people.update_user(ctx, by(request), person, after)
            return await _user(request, uid, base)

    @route.delete("/api/scim/v2/Users/{uid}")
    async def delete_user(uid: str, request: Request) -> Response:
        await admitted(request)
        async with write_txn():
            await people.delete_user(ctx, by(request), await people.find_user(ctx, uid))
        return answer(None, 204)

    # -- groups ------------------------------------------------------------------------------------

    async def _group(request: Request, gid: str, base: str, status: int = 200) -> Response:
        group, _data = await people.find_group(ctx, gid)
        [resource] = await people.show_groups(ctx, [group], base, members=True)
        where = str(resource["meta"]["location"]) if status == 201 else ""
        return answer(shown(request, resource), status, where)

    @route.get("/api/scim/v2/Groups")
    async def list_groups(request: Request) -> Response:
        base = await admitted(request)
        condition, start, count = window(request)
        # Entra looks a group up with its members left out: thousands of rows it does not want.
        members = "members" in shown(request, {"members": True})
        async with store.reading():
            found = await people.list_groups(ctx, condition, start, count, base, members=members)
        return listed(request, found, start)

    @route.get("/api/scim/v2/Groups/{gid}")
    async def read_group(gid: str, request: Request) -> Response:
        base = await admitted(request)
        async with store.reading():
            return await _group(request, gid, base)

    @route.post("/api/scim/v2/Groups")
    async def create_group(request: Request) -> Response:
        base = await admitted(request)
        data = scim.group_from(await _body(request))
        async with write_txn():
            gid = await people.create_group(ctx, by(request), data)
            return await _group(request, str(gid), base, 201)

    @route.put("/api/scim/v2/Groups/{gid}")
    async def replace_group(gid: str, request: Request) -> Response:
        base, body = await admitted(request), await _body(request)
        async with write_txn():
            group, before = await people.find_group(ctx, gid)
            await people.update_group(ctx, by(request), group, before, scim.group_from(body))
            return await _group(request, gid, base)

    @route.patch("/api/scim/v2/Groups/{gid}")
    async def change_group(gid: str, request: Request) -> Response:
        """Answers 204: a group may have thousands of members, and the client knows what it
        changed (RFC 7644 §3.5.2)."""
        await admitted(request)
        body = await _body(request)
        async with write_txn():
            group, before = await people.find_group(ctx, gid)
            after = scim.patched_group(before, body)
            await people.update_group(ctx, by(request), group, before, after)
        return answer(None, 204)

    @route.delete("/api/scim/v2/Groups/{gid}")
    async def delete_group(gid: str, request: Request) -> Response:
        await admitted(request)
        async with write_txn():
            group, data = await people.find_group(ctx, gid)
            await people.delete_group(ctx, by(request), group, data)
        return answer(None, 204)

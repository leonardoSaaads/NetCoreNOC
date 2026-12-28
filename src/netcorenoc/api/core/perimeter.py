"""**The HTTP security boundary.** Read this file first if you are reviewing security.

Everything here decides *whether a request may proceed*; nothing here decides *what it returns*.
That is the whole criterion (DECISIONS #76), and it is why the write-side scope check lives beside
the read-side one even though the two sat four hundred lines apart in v0.7.1's `api.py`.

The order the steps run, and what the perimeter does and does not own, are described once — not
restated here — in `docs/architecture/DESIGN.md` § "v0.7.2 — the perimeter as a named component".

The perimeter owns no domain rule and makes no authorization decision of its own: capability
resolution is `rbac.resolve_capabilities` and scope resolution is `shaping.visible_nes`, both
called, never reimplemented. Route modules **receive** the bound helpers below on `AppContext`;
none of them may implement one.
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Collection
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, Response

from netcorenoc.api.core import advisor_gate
from netcorenoc.api.core.denied import DENIED_ACTION as DENIED_ACTION
from netcorenoc.api.core.governance_cache import GovernancePolicies
from netcorenoc.api.core.ratelimit import (
    PREVIEW_RATE_CAPACITY as PREVIEW_RATE_CAPACITY,
)
from netcorenoc.api.core.ratelimit import (
    PREVIEW_RATE_REFILL as PREVIEW_RATE_REFILL,
)
from netcorenoc.api.core.ratelimit import RATE_CAPACITY as RATE_CAPACITY
from netcorenoc.api.core.ratelimit import RATE_REFILL as RATE_REFILL
from netcorenoc.api.core.ratelimit import RateLimiter as RateLimiter
from netcorenoc.crosscutting import rbac, shaping
from netcorenoc.crosscutting.auditing import audit
from netcorenoc.crosscutting.identity import auth
from netcorenoc.store.core import rows

if TYPE_CHECKING:
    from netcorenoc.store import Store

MUTATING = frozenset({"POST", "PUT", "PATCH", "DELETE"})

CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "font-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'"
)
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}
BOOTSTRAP_ALLOWED = frozenset(
    {("POST", "/api/logout"), ("GET", "/api/me"), ("POST", "/api/password")}
)
#: ADR #508: which plane the request being served is in — the NOC's for every `/api/noc/` route —
#: set by `security` with the route, read by `scope_for`. A person may reach a customer's NOC and
#: none of its brokers, or the reverse, so one route decides which of their two scopes applies, in
#: one place no route can forget.
_PLANE: ContextVar[str] = ContextVar("netcorenoc_plane", default="broker")


#: The scope just resolved, and for whom: `security` asks before every route, and the route asks
#: again. An answer this young is the same answer; the live-events stream, which goes on for hours,
#: resolves it afresh each time.
_SEEN: ContextVar[tuple[str | None, shaping.ScopePolicy, float, shaping.Scope] | None] = ContextVar(
    "netcorenoc_scope", default=None
)
_YOUNG_S = 1.0


def limited_admin(principal: auth.Principal, policy: shaping.ScopePolicy | None) -> bool:
    """An admin the visibility policy limits to brokers or customers (ADR #508). Never the owner."""
    return shaping.limits_admin(principal.role, principal.ref, principal.is_owner, policy)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _route_path(request: Request) -> str:
    route = request.scope.get("route")
    return getattr(route, "path", request.url.path)


class Perimeter:
    """The security boundary as one object, constructed once per application.

    A class rather than free functions because the eleven closures this replaces captured
    ``store``, ``governance``, ``limiter`` and ``warnings`` from ``create_app``'s scope: free
    functions would each have grown a parameter, every call site would have changed, and the proof
    that no handler body moved would have been lost with them (DECISIONS #77). The bodies below are
    the v0.7.1 closure bodies character for character, under exactly one substitution — a captured
    free variable became an attribute of ``self``.

    Constructible outside :func:`~netcorenoc.api.app.create_app`, which is convenient for tests and
    is a second way to instantiate the authorization machinery. It holds no state a caller could not
    already reach through ``store``, so this grants nothing; it is named in
    ``docs/security/SECURITY-REVIEW-0.7.2.md`` rather than left to be discovered.
    """

    def __init__(
        self,
        store: Store,
        *,
        rate_capacity: float,
        rate_refill: float,
        warnings: Callable[[], list[str]] | None,
    ) -> None:
        self._store = store
        self.governance = GovernancePolicies(store)
        self._limiter = RateLimiter(rate_capacity, rate_refill)
        self._warnings = warnings

    def all_warnings(self) -> list[str]:
        """Operator warnings from the process plus any from an unreadable governance policy."""
        return [*(self._warnings() if self._warnings else []), *self.governance.warnings()]

    async def security_headers(
        self, request: Request, call_next: Callable[..., Awaitable[Response]]
    ) -> Response:
        with rows.nobody():  # ADR #610: until `security` knows who asks, no customer's rows
            response = await call_next(request)
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        # v0.25.0 (ADR #402): a profile photo is the one API answer a browser should keep. Its URL
        # carries the photo's digest, so a kept copy can never be stale, and `private` keeps it out
        # of any shared cache. Every other /api answer is still never stored.
        photo = request.url.path.startswith("/api/avatars/") and response.status_code in (200, 304)
        if request.url.path.startswith("/api") and not photo:
            response.headers["Cache-Control"] = "no-store"
        return response

    async def audit_row(
        self,
        request: Request,
        principal: auth.Principal | None,
        action: str,
        outcome: str,
        *,
        actor: str | None = None,
        role: str | None = None,
        object_type: str | None = None,
        object_id: str | None = None,
        details: dict[str, Any] | None = None,
        customers: Collection[int] | None = None,
    ) -> None:
        """One audit row for this request. Whose it is follows from its object (ADR #611); on a
        customer's own route the customer is said by the path, whatever the object."""
        path = request.path_params.get("customer_id")
        if customers is None and object_type != "organization" and path is not None:
            customers = await self._store.audit_whose("organization", str(path))
        await audit.write_event(
            self._store,
            ts=time.time(),
            actor=actor if actor is not None else (principal.actor if principal else "-"),
            role=role if role is not None else (principal.role if principal else None),
            source_ip=_client_ip(request),
            action=action,
            outcome=outcome,
            object_type=object_type,
            object_id=object_id,
            details=details,
            customers=customers,
        )

    @contextlib.asynccontextmanager
    async def write_txn(self) -> AsyncIterator[None]:
        """**THE** write boundary: one mutation, one transaction, one audit row.

        `Store` has a single writer connection shared by the engine task and every API
        request, so a `commit()` from *any* caller commits everything pending on it, whoever issued
        it. v0.7.0's `main.py` rolled back on its batch path and `api.py` rolled back nowhere: a
        handler that mutated and then raised left the statement pending, and the **next commit from
        an unrelated caller adopted it**. The mutation landed with no audit row, which contradicts
        F31's "every change is attributable".

        Used by every mutating handler, so the discipline is implemented once rather than repeated
        as a `try/except` in twenty places — twenty copies is twenty chances to forget, and the one
        that is forgotten is invisible until it is exploited (DECISIONS #73).

        A handler that must make an audit row durable *even though the request fails* — a denied
        login, a rejected password change — still commits explicitly before raising. The rollback
        below then has nothing left to undo, so the two compose without an exemption.

        Note for v0.7.2 (DECISIONS #74): this belongs to the perimeter block and moves to
        `perimeter.py` with `scope_for`, `audit_row`, and the security dependency.
        """
        async with self._store.lock:
            try:
                yield
            except BaseException:
                await self._store.rollback()
                raise
            await self._store.commit()

    async def resolve_identity(
        self, request: Request, *, touch: bool = True
    ) -> auth.Principal | None:
        """Who is asking — and the session's or token's last use — **without `store.lock`**.

        Every request passes here, so under SQLite every request queued behind the engine's batch
        before its route ran at all. The only rows touched are the session's and the token's, which
        nothing in the process holds in memory, so they are written on a pooled connection
        (`store.side_write`, ADR #452) — and at most every `auth.TOUCH_EVERY_S`, so most requests
        read one row and write nothing. ``touch=False`` writes nothing at all: the event stream
        re-checks its caller with it, and an open tab must not keep an idle session alive.
        """
        now = time.time()
        header = request.headers.get("authorization", "")
        bearer = header.removeprefix("Bearer ").strip() if header.startswith("Bearer ") else ""
        cookie = request.cookies.get(auth.COOKIE_NAME)
        if not bearer and not cookie:
            return None
        async with self._store.side_write() if touch else self._store.reading():
            if bearer:
                return await auth.resolve_bearer(self._store, bearer, now, touch=touch)
            assert cookie is not None
            return await auth.resolve_session(self._store, cookie, now, touch=touch)

    def csrf_ok(self, request: Request) -> bool:
        origin = request.headers.get("origin") or request.headers.get("referer")
        if not origin:
            return False
        if urlsplit(origin).netloc != request.headers.get("host"):
            return False
        return request.headers.get("x-netcorenoc-client") == "ui"

    async def flush_governance_fallbacks(self, request: Request) -> None:
        """Audit each newly-detected malformed policy once. Caller must not hold ``store.lock``."""
        while self.governance.pending_fallbacks:
            kind, reason = self.governance.pending_fallbacks.pop(0)
            async with self._store.lock:
                await self.audit_row(
                    request,
                    None,
                    "governance.fallback",
                    "error",
                    actor="system",
                    role=None,
                    object_type="governance_policy",
                    object_id=kind,
                    details={"kind": kind, "reason": reason},
                )
                await self._store.commit()

    async def security(self, request: Request) -> auth.Principal:
        method, path = request.method, _route_path(request)
        # (1) CSRF — every mutation the cookie authenticates: any header but a Bearer one leaves
        # the identity to the cookie, so it does not exempt the request (ADR #453).
        cookie_mutation = (
            method in MUTATING
            and bool(request.cookies.get(auth.COOKIE_NAME))
            and not request.headers.get("authorization", "").startswith("Bearer ")
        )
        if cookie_mutation and not self.csrf_ok(request):
            raise HTTPException(status_code=403, detail="CSRF check failed")
        # (2) identity
        principal = await self.resolve_identity(request)
        if principal is None:
            raise HTTPException(status_code=401, detail="authentication required")
        # (3) bootstrap gate
        if principal.must_change_password and (method, path) not in BOOTSTRAP_ALLOWED:
            raise HTTPException(status_code=403, detail="password change required")
        # (4) rate limit — before RBAC, so a flood of refused requests is refused cheaply too
        # (ADR #453). A request the appliance made to itself (`asgi_call`) was paid for once. The
        # bucket is the caller's own (ADR #528): a NOC behind one NAT or reverse proxy is many
        # people at one address, and one busy console must not answer the others with 429.
        paid = request.scope.get("netcorenoc.in_process") is True
        key = principal.ref or _client_ip(request)
        if not (paid or self._limiter.allow(key, time.monotonic())):
            raise HTTPException(
                status_code=429, detail="rate limit exceeded", headers={"Retry-After": "1"}
            )
        # (5) RBAC (single source of truth). v0.7.0: the capability set is resolved per request as
        # `ceiling(role) ∩ stored policy` — the compiled map is the first operand, so no stored
        # policy can put a capability here that `PERMISSIONS` does not already grant this role
        # (DECISIONS #53). This is the ONLY authorization decision in the file; `role_allows` is
        # deliberately not called here any more, because it answers the ceiling question rather
        # than the "does this principal hold it right now?" question.
        async with self._store.reading():
            await self.governance.load()
        await self.flush_governance_fallbacks(request)
        capabilities = rbac.resolve_capabilities(
            principal.role, principal.ref, self.governance.capability
        )
        if limited_admin(principal, self.governance.scope):
            # ADR #508: a limited admin administers its own brokers and customers, never the
            # appliance — nothing that could widen its own reach.
            capabilities = capabilities - rbac.ESTATE_ADMIN
        request.state.capabilities = capabilities
        _PLANE.set("noc" if path.startswith("/api/noc/") else "broker")
        permission = rbac.permission_for(method, path)
        if permission is None or permission not in capabilities:
            # "Should this denial be audited?" is decided by the single rbac source.
            if permission in rbac.AUDITED_DENIED_PERMISSIONS:
                async with self._store.lock:
                    await self.audit_row(
                        request,
                        principal,
                        DENIED_ACTION[permission],
                        "denied",
                        object_type="route",
                        object_id=f"{method} {path}",
                    )
                    await self._store.commit()
            raise HTTPException(status_code=403, detail="insufficient role")
        if (method, path) in advisor_gate.REFUSED:
            await advisor_gate.refuse(self._store, principal)  # ADR #519
        request.state.principal = principal
        _SEEN.set(None)
        await self.scope_for(principal)  # ADR #610: before any handler reads a customer's row
        return principal

    async def scope_for(self, principal: auth.Principal) -> shaping.Scope:
        """Resolve this principal's visible-NE set. **The** scope decision site.

        Short-circuits before touching the database for an admin (never scoped) and for an
        appliance with no scope policy (parity), which is why an un-configured install pays nothing
        for this feature and every read path below runs its unmodified v0.6.0 query.
        """
        scope = await self.full_scope_for(principal)
        # ADR #508: a `/api/noc/` route is decided by the NOC plane's own view of this principal.
        scope = scope.for_noc() if _PLANE.get() == "noc" else scope
        rows.limit(None if scope.unrestricted else scope.orgs)  # and the database holds to it
        return scope

    async def full_scope_for(self, principal: auth.Principal) -> shaping.Scope:
        """Both planes' views of this principal, whichever route is being served (`/api/me`).

        The super admin is never scoped (ADR #508), nor an admin the policy does not limit.
        """
        policy = self.governance.scope
        if policy is None or shaping.never_scoped(
            principal.role, principal.ref, principal.is_owner, policy
        ):
            return shaping.UNRESTRICTED
        if policy.malformed:
            return shaping.DENY_ALL  # fail closed; the admin who must fix it is never scoped
        now, seen = time.monotonic(), _SEEN.get()
        if seen and seen[:2] == (principal.ref, policy) and now - seen[2] < _YOUNG_S:
            return seen[3]
        async with self._store.reading():
            nes = await self._store.list_ne_for_scope()
        scope = shaping.visible_nes(principal.role, principal.ref, policy, nes)
        _SEEN.set((principal.ref, policy, now, scope))
        return scope

    async def situation_in_scope(self, sid: int, scope: shaping.Scope) -> bool:
        """Is any member alarm of this situation in scope? The write-side membership test.

        Deliberately the **same predicate** `project_situation_detail` uses to decide whether a
        situation is visible at all, reused rather than restated, so a read and a write can never
        disagree about what "yours" means. A second copy would drift one-directionally and silently.

        Returns before touching the database when the scope is unrestricted, so an appliance with
        no policy pays nothing for the perimeter — and so this stays the one place the question is
        answered, rather than every caller re-deciding when to ask it.
        """
        if scope.unrestricted:
            return True
        async with self._store.reading():
            members = await self._store.situation_member_ne(sid)
        return any(scope.allows_ne(ne_id) for ne_id in members.values())

    async def hidden_member_ids(self, sid: int, scope: shaping.Scope) -> frozenset[int]:
        """**Which** of this situation's members the principal could not see (v0.8.0 §5.5).

        The scope fingerprint's third field, and — from v0.9.2 — the input to its fourth.
        `situation_in_scope` answers *"may they label it at all?"*; this answers *"which part of it
        was hidden when they did?"*, and the second question is what makes the label interpretable
        later: a verdict over four visible members of a nine-member situation is a statement about
        four, and a *mark* on one of the other five is an assertion the operator was not in a
        position to make (F47).

        **The set rather than the count, and that is the whole change in v0.9.2.** `LabelScope`
        needs both `scope_redacted_members` (how much of the bag was hidden) and
        `excluded_reconciled_out_of_scope` (how much of the *assertion* was blind), and the two must
        come from **one** read of one predicate. Two reads are two answers that can drift, which is
        the reasoning `situation_in_scope` and this method already share `situation_member_ne` and
        `scope.allows_ne` for (DECISIONS #59, #137) — so the count is `len()` of this, at the one
        call site that needs it, rather than a second query.

        Empty for an unrestricted scope, without touching the database — the parity path stays free.
        """
        if scope.unrestricted:
            return frozenset()
        async with self._store.reading():
            members = await self._store.situation_member_ne(sid)
        return frozenset(
            alarm_id for alarm_id, ne_id in members.items() if not scope.allows_ne(ne_id)
        )

    async def audit_scope_denial(
        self,
        request: Request,
        principal: auth.Principal,
        action: str,
        object_type: str,
        object_id: str,
    ) -> None:
        """Record a scope-denied write. The caller still receives the indistinguishable 404.

        The denial is audited under the action the caller attempted, so a scoped principal probing
        the write surface leaves a trail even though the response tells them nothing.
        """
        async with self.write_txn():
            await self.audit_row(
                request,
                principal,
                action,
                "denied",
                object_type=object_type,
                object_id=object_id,
                details={"reason": "out of visibility scope"},
            )

"""NOC → Customers → Records: what is kept of a customer, and what was done about it (ADR #611).

* **How long** its closed cases are kept: the files in them, and all that was written. For good
  until somebody says otherwise, and never less than thirty days. What a shorter time would erase
  today is counted first, and erasing anything asks the person to prove who they are.
* **Its part of the audit log**: every act on its book, its cases, its credentials, its devices,
  who did it and from where — read, and taken away as the same lines the whole log exports.

Both are `records.manage`: an admin's, and the customer's own admin holds it, unlike the whole
log. A row about two customers is seen by both, and a reader limited to one of them is not shown
its details, where the other could be named.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Mapping
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from netcorenoc.api.core import stepup_gate
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.customers.customer_view import visible_customer
from netcorenoc.api.models.records import LEAST, MOST, KeepingIn
from netcorenoc.crosscutting import shaping
from netcorenoc.crosscutting.auditing import audit
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.noc import keeping

#: Audit rows per page of a streamed export.
EXPORT_PAGE = 2000
Days = Annotated[int | None, Query(ge=LEAST, le=MOST)]


def seen_by(row: Mapping[str, Any], scope: shaping.Scope) -> dict[str, Any]:
    """The row as this reader may see it: its details only if all of it is theirs."""
    whole = scope.unrestricted or all(scope.allows_org(int(c)) for c in row["customers"] or ())
    out = {k: v for k, v in dict(row).items() if k != "customers"}
    return out if whole else {**out, "details": "{}", "shared": True}


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the records' routes on `app`."""
    store, security = ctx.store, ctx.security
    route = DeclaredRoutes(app)

    async def answer(customer_id: int, asked: KeepingIn | None = None) -> dict[str, Any]:
        async with store.reading():
            now = await store.customer_keeping(customer_id)
            files, cases = (
                (asked.files_days, asked.cases_days)
                if asked is not None
                else (now["files_days"], now["cases_days"])
                if now
                else (None, None)
            )
            held = await store.closed_cases(customer_id, files, cases, time.time())
        return {
            "files_days": now["files_days"] if now else None,
            "cases_days": now["cases_days"] if now else None,
            "updated_at": now["updated_at"] if now else None,
            "updated_by": now["updated_by"] if now else None,
            "choices": keeping.CHOICES,
            "closed": held["closed"],
            "since": held["since"],
            "shared": held["shared"],
            "erases": {"files": held["files"], "cases": held["cases"]},
        }

    @route.get("/api/noc/customers/{customer_id}/records", operation_id="noc_customer_records")
    async def read_records(
        customer_id: int,
        files_days: Days = None,
        cases_days: Days = None,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """How long its closed cases are kept, and how many there are; with ``files_days`` or
        ``cases_days``, how many a rule like that would erase today."""
        await visible_customer(ctx, principal, customer_id)
        what_if = files_days is not None or cases_days is not None
        asked = KeepingIn(files_days=files_days, cases_days=cases_days) if what_if else None
        return await answer(customer_id, asked)

    @route.post(
        "/api/noc/customers/{customer_id}/records", operation_id="noc_keep_customer_records"
    )
    async def keep_records(
        customer_id: int,
        body: KeepingIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Say how long its closed cases are kept; null is for good. Where that erases something
        today, it takes a step-up: it cannot be taken back."""
        await visible_customer(ctx, principal, customer_id)
        would = (await answer(customer_id, body))["erases"]
        proof: dict[str, Any] = {}
        if any(would.values()):
            confirmed = await stepup_gate.confirm(
                ctx,
                request,
                principal,
                body.stepup,
                action="noc.records.keep",
                object_type="organization",
                object_id=str(customer_id),
            )
            proof = confirmed.audit()
        async with ctx.write_txn():
            was = await store.customer_keeping(customer_id) or {}
            await store.set_customer_keeping(
                customer_id, body.files_days, body.cases_days, time.time(), principal.actor
            )
            await ctx.perimeter.audit_row(
                request,
                principal,
                "noc.records.keep",
                "ok",
                object_type="organization",
                object_id=str(customer_id),
                details={
                    "files_days": [was.get("files_days"), body.files_days],
                    "cases_days": [was.get("cases_days"), body.cases_days],
                    "erases": would,
                    **proof,
                },
            )
        return await answer(customer_id)

    @route.get("/api/noc/customers/{customer_id}/audit", operation_id="noc_customer_audit")
    async def read_audit(
        customer_id: int,
        request: Request,
        limit: Annotated[int, Query(ge=1, le=500)] = 100,
        since: float | None = None,
        until: float | None = None,
        outcome: str | None = None,
        q: Annotated[str, Query(max_length=100)] = "",
        before: int | None = None,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """The audit rows about this customer, the newest first; ``before``, an id, for the next
        page. The read is in the log too."""
        await visible_customer(ctx, principal, customer_id)
        if outcome is not None and outcome not in audit.OUTCOMES:
            raise HTTPException(status_code=400, detail="outcome: ok, denied or error")
        scope = await ctx.scope_for(principal)
        async with ctx.write_txn():
            rows = await store.list_audit(
                limit,
                since=since,
                until=until,
                outcome=outcome,
                text=q.strip() or None,
                before_id=before,
                customer=customer_id,
            )
            await ctx.perimeter.audit_row(
                request,
                principal,
                "noc.records.read",
                "ok",
                object_type="organization",
                object_id=str(customer_id),
                details={"count": len(rows)},
            )
        return {"rows": [seen_by(row, scope) for row in rows], "more": len(rows) == limit}

    @route.get(
        "/api/noc/customers/{customer_id}/audit/export", operation_id="noc_export_customer_audit"
    )
    async def export_audit(
        customer_id: int, request: Request, principal: auth.Principal = Depends(security)
    ) -> StreamingResponse:
        """The audit rows about this customer as NDJSON, each with its hash and the one before it.
        A line proves itself; that none is missing, only the whole log can show."""
        await visible_customer(ctx, principal, customer_id)
        scope = await ctx.scope_for(principal)
        async with ctx.write_txn():
            last_id, _hash = await store.audit_tail()
            await ctx.perimeter.audit_row(
                request,
                principal,
                "noc.records.export",
                "ok",
                object_type="organization",
                object_id=str(customer_id),
            )

        async def lines() -> AsyncIterator[str]:
            after = 0
            while True:
                async with store.reading():
                    page = await store.audit_page(after, last_id, EXPORT_PAGE, customer_id)
                yield "".join(
                    audit.export_line(
                        row if (said := seen_by(row, scope)) and "shared" not in said else said
                    )
                    + "\n"
                    for row in page
                )
                if len(page) < EXPORT_PAGE:
                    return
                after = int(page[-1]["id"])

        return StreamingResponse(lines(), media_type="application/x-ndjson")

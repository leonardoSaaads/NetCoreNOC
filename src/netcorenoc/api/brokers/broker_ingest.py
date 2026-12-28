"""A remote proxy's door: `POST /api/brokers/ingest` (ADR #494).

A broker in **proxy** mode is a small NetCoreNOC proxy in the customer's network
(`python -m netcorenoc proxy`). It receives the traps there, spools them on its own disk so a link
that drops loses nothing, and forwards them here over HTTPS in numbered batches. This route is in
`rbac.PUBLIC_ROUTES` because no person or service account calls it: **the proxy's token is its
identity**, and it names exactly one broker. What keeps that safe:

* **The token is never stored.** Only its SHA-256, compared against every proxy broker's in
  constant time and without stopping at the first match, so the time an answer takes says nothing
  about how close a guess came. A broker switched off refuses its proxy with 403.
* **Bounded.** A token bucket per client address — and a much smaller one for failed tokens, so a
  guessing client is refused before it reaches the database. The body limit (1 MiB) and
  `MAX_PROXY_RECORDS` bound one batch; every record must be a plain trap record (``R``) that
  parses, or the whole batch is refused: a proxy cannot claim a port or another broker.
* **A probe is not a batch** (ADR #512). `netcorenoc-proxy test` sends an empty batch with an
  identifier; the broker records it and when, for its page to show, and leaves the numbering alone.
* **It is given what it reads its devices with** (ADR #612): the accesses of the broker its token
  names and of no other, in the answer to its own call, which it makes over HTTPS alone. They are
  never in a log, and it writes them nowhere.
* **Durable before it is acknowledged.** The records are written to the spool through the ingest
  process — the spool's one writer — and fsynced before this answers 200. A batch the proxy sends
  again, because our answer did not reach it, is recognised by its numbers and not spooled twice.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import logging
import time
from typing import Any

from fastapi import FastAPI, HTTPException, Request

from netcorenoc.api.brokers.broker_token import bearer, named, speaks_for
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.core.perimeter import RateLimiter, _client_ip
from netcorenoc.api.models.brokers import ProxyBatchIn
from netcorenoc.ingest.pipeline import records

log = logging.getLogger("netcorenoc")

#: Per client address: a proxy sends a batch every second or so while its traps flow.
BATCH_CAPACITY, BATCH_REFILL = 60.0, 20.0
#: Per client address, failed tokens only: three, then one a minute.
FAILURE_CAPACITY, FAILURE_REFILL = 3.0, 1.0 / 60.0


def _decoded(body: ProxyBatchIn) -> list[bytes]:
    """The batch as spool records, or 422: every one a plain trap record that parses."""
    out: list[bytes] = []
    for text in body.records:
        try:
            payload = base64.b64decode(text, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(status_code=422, detail="a record is not base64") from exc
        if payload[:1] != b"R":
            raise HTTPException(status_code=422, detail="a record is not a trap record (R)")
        try:
            records.unraw(payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"a record does not parse: {exc}") from exc
        out.append(payload)
    return out


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the proxy's door on `app`."""
    store, engine, write_txn, watch = ctx.store, ctx.engine, ctx.write_txn, ctx.watch
    reader = ctx.reader
    route = DeclaredRoutes(app)
    batches = RateLimiter(BATCH_CAPACITY, BATCH_REFILL)
    failures = RateLimiter(FAILURE_CAPACITY, FAILURE_REFILL)
    # One batch at a time per broker, so two copies of a batch cannot both be judged new.
    locks: dict[int, asyncio.Lock] = {}

    async def _broker(request: Request, client: str) -> int:
        async with store.reading():
            found = named(await store.broker_token_hashes(), bearer(request))
            if found is not None:
                await speaks_for(store, found[0])
        if found is None:
            failures.allow(client, time.monotonic())
            log.warning("proxy ingest: unknown token from %s", client)
            raise HTTPException(status_code=401, detail="unknown proxy token")
        if not found[1]:
            raise HTTPException(status_code=403, detail="this broker is switched off")
        return found[0]

    def _orders(broker_id: int, held: str | None) -> str | dict[str, Any]:
        """What this proxy is to do besides forwarding (ADR #605): the revision alone, unless it
        said which one it holds and that is not this one."""
        revision, asked = watch.asked(broker_id)
        if not revision:
            return revision  # just started, and nothing read yet: the proxy keeps what it has
        syslog = engine.lanes.syslog.policy(broker_id)  # ADR #606
        revision = f"{revision}-{int(syslog[1])}-{syslog[2]}-{int(syslog[3])}"
        if held is None or held == revision:
            return revision
        return {"revision": revision, "watch": asked, "syslog": syslog}

    @route.post("/api/brokers/ingest")
    async def ingest(body: ProxyBatchIn, request: Request) -> dict[str, Any]:
        """Accept a numbered batch of a proxy's traps. See the module docstring."""
        client = _client_ip(request)
        now = time.monotonic()
        if failures.spent(client, now) or not batches.allow(client, now):
            raise HTTPException(status_code=429, detail="rate limit exceeded")
        broker_id = await _broker(request, client)
        report = {"host": body.host, "backlog": body.backlog, "dropped": body.dropped}
        if body.probe is not None:  # ADR #512: `netcorenoc-proxy test` — seen, never numbered
            async with write_txn():
                await store.proxy_probe(
                    broker_id,
                    body.probe,
                    now=time.time(),
                    address=client,
                    version=body.version,
                    report=report,
                )
            return {"accepted": body.last, "spooled": 0, "probe": body.probe}
        spool = engine.proxy_spool
        if spool is None:
            raise HTTPException(
                status_code=503, detail="this appliance has no trap spool; send the batch again"
            )
        payloads = _decoded(body)
        async with locks.setdefault(broker_id, asyncio.Lock()):
            async with store.reading():
                seen = await store.proxy_seq(broker_id, body.stream)
            fresh = max(0, body.last - max(seen, body.first - 1))
            new = payloads[len(payloads) - fresh :] if fresh else []
            if new and not await spool([records.for_broker(broker_id, p) for p in new]):
                raise HTTPException(
                    status_code=503, detail="the spool did not take the batch; send it again"
                )
            async with write_txn():
                await store.proxy_accept(
                    broker_id,
                    body.first,
                    body.last,
                    time.time(),
                    client,
                    body.version,
                    body.stream,
                    report=report if any(v is not None for v in report.values()) else None,
                )
        if body.heard is not None:
            await watch.told(broker_id, body.heard.answers, body.heard.silent, body.heard.at)
        if body.syslog is not None:
            engine.lanes.syslog.told(broker_id, body.syslog)
        out: dict[str, Any] = {}
        if body.reads is not None:  # ADR #612: its broker's devices, and the access to them
            if body.reads:
                try:
                    await reader.told(broker_id, body.reads)
                except ValueError as exc:  # its traps are in: no reason to have them sent again
                    log.warning("broker %d: its proxy's readings: %s", broker_id, exc)
            out["reads"] = await reader.orders(broker_id)
        if orders := _orders(broker_id, body.orders):
            out["orders"] = orders
        return {
            "accepted": body.last,
            "spooled": len(new),
            **out,
        }

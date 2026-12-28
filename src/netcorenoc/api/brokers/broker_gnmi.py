"""The gNMI collector beside a broker asks which devices to subscribe to (ADR #612).

gNMI telemetry is collected by gNMIc, outside the appliance (ADR #607). Until now somebody wrote
its list of devices, and their password, in its file. It asks here instead (gNMIc's HTTP loader):
the broker's devices and the broker's own gNMI access to each, so a device that is added is
subscribed to within a minute, and no password stays in a file on that machine.

`GET /api/brokers/gnmi/targets` is in `rbac.PUBLIC_ROUTES`: **the collector's token is its
identity**, and names exactly one broker. The token is kept as its hash and compared in constant
time; failed ones are few a minute. The answer holds passwords, so it is given over HTTPS or on this
same host, and to nobody else.
"""

from __future__ import annotations

import ipaddress
import logging
import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.brokers.broker_token import bearer, issue_token, named, speaks_for
from netcorenoc.api.core import stepup_gate
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.core.perimeter import RateLimiter, _client_ip
from netcorenoc.api.models.brokeraccess import SideIn
from netcorenoc.crosscutting.identity import auth
from netcorenoc.crosscutting.sealing import brokeraccess
from netcorenoc.crosscutting.sealing.vault import VaultError
from netcorenoc.store.core import rows

log = logging.getLogger("netcorenoc")

COLLECTOR_PREFIX = "ncg_"  # nosec B105 - a marker in front of a random token, not a credential
FAILURE_CAPACITY, FAILURE_REFILL = 3.0, 1.0 / 60.0
#: gNMIc asks once a minute by default.
ASK_CAPACITY, ASK_REFILL = 10.0, 0.5
NOT_ENCRYPTED = "the answer holds passwords: ask over https://, or from this same host"


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the collector's door and its token on `app`."""
    store, security, write_txn = ctx.store, ctx.security, ctx.write_txn
    route = DeclaredRoutes(app)
    asks = RateLimiter(ASK_CAPACITY, ASK_REFILL)
    failures = RateLimiter(FAILURE_CAPACITY, FAILURE_REFILL)

    def _private(request: Request, client: str) -> bool:
        if ctx.tls_enabled or request.url.scheme == "https":
            return True
        try:
            return ipaddress.ip_address(client).is_loopback
        except ValueError:
            return False

    @route.get("/api/brokers/gnmi/targets")
    async def gnmi_targets(request: Request) -> dict[str, dict[str, Any]]:
        """The devices of the collector's broker, as gNMIc's HTTP loader reads them."""
        client, now = _client_ip(request), time.monotonic()
        if failures.spent(client, now) or not asks.allow(client, now):
            raise HTTPException(status_code=429, detail="rate limit exceeded")
        if not _private(request, client):
            raise HTTPException(status_code=403, detail=NOT_ENCRYPTED)
        async with store.reading():
            with rows.appliance():  # which broker's it is: every one's is compared
                found = named(await store.collector_hashes(), bearer(request))
            if found is None:
                failures.allow(client, now)
                log.warning("gNMI collector: unknown token from %s", client)
                raise HTTPException(status_code=401, detail="unknown collector token")
            broker_id, enabled = found
            if not enabled:
                raise HTTPException(status_code=403, detail="this broker is switched off")
            await speaks_for(store, broker_id)
            devices = [ipaddress.ip_address(ip) for ip in await store.broker_devices(broker_id)]
            accesses = await store.broker_access_sealed(broker_id, ("gnmi",))
        out: dict[str, dict[str, Any]] = {}
        for row in accesses:  # the narrowest network first, and the first one is a device's
            net = ipaddress.ip_network(row["host"])
            mine = [ip for ip in devices if ip.version == net.version and ip in net]
            mine = [ip for ip in mine if str(ip) not in out]
            if not mine:
                continue
            try:
                fields = brokeraccess.opened(row)
            except VaultError:
                log.warning("broker %d: its access %d cannot be opened", broker_id, row["id"])
                continue
            for ip in mine:  # the name is the device's address: the alarms are put on it by that
                out[str(ip)] = {
                    "address": f"{f'[{ip}]' if ip.version == 6 else ip}:{row['port']}",
                    "username": fields["username"],
                    "password": fields["password"],
                    "skip-verify": row["protocol_version"] != "TLS",
                }
        async with write_txn():
            await store.collector_seen(broker_id, time.time(), client, len(out))
        return out

    @route.post("/api/brokers/{broker_id}/collector")
    async def set_collector(
        broker_id: int,
        body: SideIn,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """A token for the broker's gNMI collector, shown once; the one before stops. ``on`` false
        ends it. A new one takes a step-up."""
        async with store.reading():
            if await store.broker(broker_id) is None:
                raise HTTPException(status_code=404, detail="no such broker")
        details: dict[str, Any] = {"on": body.on}
        token = digest = None
        if body.on:
            outcome = await stepup_gate.confirm(
                ctx,
                request,
                principal,
                body.stepup,
                action="broker.collector",
                object_type="broker",
                object_id=str(broker_id),
            )
            details |= outcome.audit()
            token, digest, _last = issue_token(COLLECTOR_PREFIX)
        async with write_txn():
            await store.set_broker_collector(broker_id, digest, time.time(), principal.actor)
            await ctx.perimeter.audit_row(
                request,
                principal,
                "broker.collector",
                "ok",
                object_type="broker",
                object_id=str(broker_id),
                details=details,
            )
            collector = await store.broker_collector(broker_id)
        return {"token": token, "collector": collector}

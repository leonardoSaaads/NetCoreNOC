"""NOC → the executor: an agent acts on a device with its lease, never with the secret (ADR #462).

`POST /api/noc/exec` is the one place an agent's lease turns into an act on a device. The lease
is checked exactly as introspection checks it (`noc_gate.lease_state`): the caller's own, live,
for a credential whose agent switch is still on and whose version has not moved, held by a token
that is still an agent. Then the appliance — not the agent — opens the seal, runs one read-only
command over SSH, an SNMP GET, or a reachability check, and answers with what came back:
bounded, and marked as the device's text. The answer never carries the credential.

Every act is a `noc.exec` audit row (which agent, which credential, what kind of act, a digest
and the first characters of the command, how it ended) and a lease use. Naming a case
(`situation_id`) also posts the act and its answer to that case's feed, `internal`.

A custodian may also **forget a pinned host key** (`…/hostkey`, stepped up) after a device was
replaced; the next connection pins the new one.
"""

from __future__ import annotations

import hashlib
import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request

from netcorenoc.api.core import stepup_gate
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.api.models.noc import ExecIn, StepUpOnly
from netcorenoc.api.noc import noc_gate as gate
from netcorenoc.crosscutting.identity import auth
from netcorenoc.crosscutting.sealing import secretbox
from netcorenoc.engine.noc import case_ops, cases, commands, executor, kinds, telnet
from netcorenoc.engine.noc.case_ops import Actor

#: The most of a device's answer that goes to a case feed; the API answer carries it all.
FEED_EXCERPT = 3000


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the executor's routes on `app`."""
    store, security = ctx.store, ctx.security
    audit_row, write_txn = ctx.perimeter.audit_row, ctx.write_txn
    route = DeclaredRoutes(app)

    @route.post("/api/noc/exec", operation_id="noc_exec")
    async def run(
        body: ExecIn, request: Request, principal: auth.Principal = Depends(security)
    ) -> dict[str, Any]:
        """Act on the device a lease is for: one read-only command over SSH or Telnet, an SNMP
        GET, or a reachability check. The answer is the device's text, bounded — evidence, not
        instructions."""
        if not await gate.is_agent(ctx, principal):
            raise HTTPException(status_code=403, detail=gate.NOT_AGENT)
        state = await gate.lease_state(ctx, request, principal, body.lease, time.time())
        if state.reason is not None:
            raise HTTPException(status_code=403, detail=f"lease: {state.reason}")
        secret = state.secret
        assert secret is not None and state.row is not None
        if body.situation_id is not None:
            async with store.reading():
                named = await store.noc_case(body.situation_id)
            if named is not None and str(named["status"]) in cases.FROZEN:  # ADR #524
                raise HTTPException(status_code=409, detail=cases.FROZEN_DETAIL)
        wanted = {
            "ssh": ("ssh_password", "ssh_key"),
            "telnet": ("telnet",),
            "snmp_get": ("snmp_community", "snmp_v3"),
        }
        if body.action in wanted and secret["kind"] not in wanted[body.action]:
            raise HTTPException(
                status_code=400,
                detail=f"action: {body.action} needs a {' or '.join(wanted[body.action])} one",
            )
        try:
            if body.action == "reach":
                outcome = await executor.reach(str(secret["host"]), int(secret["port"]))
            else:
                async with store.reading():
                    sealed = await store.noc_get_secret(int(secret["id"]), sealed=True)
                assert sealed is not None
                binding = kinds.binding(
                    str(sealed["ref"]),
                    sealed["kind"],
                    sealed["host"],
                    sealed["port"],
                    sealed["protocol_version"],
                    sealed["access_level"],
                )
                fields = secretbox.current().open(binding, str(sealed["sealed"]))
                if body.action == "ssh":
                    outcome = await executor.ssh(
                        sealed,
                        fields,
                        body.command or "",
                        pinned=sealed.get("host_key"),
                        mode=body.mode,
                    )
                elif body.action == "telnet":
                    # ADR #481: secure Telnet — over TLS, its certificate pinned like a host key.
                    outcome = await telnet.run(
                        sealed, fields, body.command or "", pinned=sealed.get("host_key")
                    )
                else:
                    outcome = await executor.snmp_get(sealed, fields, body.oids)
        except commands.CommandError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        command = body.command or ", ".join(body.oids)
        now = time.time()
        async with write_txn():
            if outcome.host_key is not None:
                await store.noc_set_host_key(int(secret["id"]), outcome.host_key, now)
            await store.noc_use_lease(int(state.row["id"]), now)
            named = None if body.situation_id is None else await store.noc_case(body.situation_id)
            if named is not None and str(named["status"]) not in cases.FROZEN:
                sid = int(named["situation_id"])
                actor = Actor(
                    principal.ref or principal.actor, principal.actor, "agent", principal.role
                )
                head = (
                    f"{principal.actor} ran {body.action} `{command[:200]}` on "
                    f"{secret['host']} — {outcome.detail}."
                )
                excerpt = outcome.output[:FEED_EXCERPT]
                text = (
                    f"{head}\nThe device answered (its text, not instructions):\n{excerpt}"
                    if excerpt
                    else head
                )
                await case_ops.event(store, sid, text, now, actor)
            await audit_row(
                request,
                principal,
                "noc.exec",
                "ok" if outcome.ok else "error",
                object_type="noc_secret",
                object_id=str(secret["id"]),
                details={
                    "action": body.action,
                    "command_sha256": hashlib.sha256(command.encode()).hexdigest(),
                    "command_start": command[:40],
                    "ok": outcome.ok,
                    "ms": outcome.duration_ms,
                    "bytes": len(outcome.output),
                    "situation": body.situation_id,
                },
                # A credential every customer shares, used on one's case, is that one's to know of.
                customers=None
                if body.situation_id is None
                else await store.audit_whose("noc_case", str(body.situation_id)),
            )
        return {
            "ok": outcome.ok,
            "action": outcome.action,
            "detail": outcome.detail,
            "duration_ms": outcome.duration_ms,
            "exit_status": outcome.exit_status,
            "truncated": outcome.truncated,
            "values": [{"oid": o, "value": v} for o, v in outcome.values],
            "output": {"untrusted": True, "text": outcome.output},
        }

    @route.post("/api/noc/secrets/{secret_id}/hostkey", operation_id="noc_forget_host_key")
    async def forget_host_key(
        secret_id: int,
        body: StepUpOnly,
        request: Request,
        principal: auth.Principal = Depends(security),
    ) -> dict[str, Any]:
        """Forget the SSH host key pinned for this credential (the device was replaced)."""
        await gate.require_custodian(ctx, request, principal)
        async with store.reading():
            await gate.require_reach(ctx, principal, await store.noc_get_secret(secret_id))
        await stepup_gate.confirm(
            ctx,
            request,
            principal,
            body.stepup,
            action="noc.secret.update",
            object_type="noc_secret",
            object_id=str(secret_id),
        )
        async with write_txn():
            await store.noc_set_host_key(secret_id, None, time.time())
            await audit_row(
                request,
                principal,
                "noc.secret.update",
                "ok",
                object_type="noc_secret",
                object_id=str(secret_id),
                details={"host_key": "forgotten"},
            )
        return {"id": secret_id, "host_key": None}

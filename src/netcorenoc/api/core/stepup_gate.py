"""The step-up gate: an act refused unless its person just proved who they are (ADRs #456, #511).

`crosscutting/identity/stepup.py` decides whether the person at the keyboard just gave their own
username, password and current authenticator code; this writes a refusal to the audit log **before**
refusing — a failed confirmation is an attempt on something worth protecting, and the log must have
it although the request fails. The vault's reveal, change and delete use it (ADR #456), and so do a
broker's removal and its proxy's new token (ADR #511): acts that cannot be taken back.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from fastapi import HTTPException, Request

from netcorenoc.api.core.perimeter import _client_ip
from netcorenoc.api.models.noc import StepUpIn
from netcorenoc.crosscutting.identity import auth, stepup

if TYPE_CHECKING:
    from netcorenoc.api.core.context import AppContext

STEP_UP_REQUIRED = "stepup: confirm your username and password to do this"


async def confirm(
    ctx: AppContext,
    request: Request,
    principal: auth.Principal,
    given: StepUpIn | None,
    *,
    action: str,
    object_type: str,
    object_id: str,
) -> stepup.StepUpOutcome:
    """The step-up, or a 403 after its refusal is in the audit log under ``action``."""
    if given is None:
        raise HTTPException(status_code=400, detail=STEP_UP_REQUIRED)
    if given.sso is not None:
        session = auth.hash_token(request.cookies.get(auth.COOKIE_NAME, ""))
        outcome = await stepup.confirm_at_provider(
            ctx.store, principal, given.sso, session, time.time()
        )
    else:
        outcome = await stepup.confirm(
            ctx.store,
            ctx.throttle,
            principal,
            username=given.username,
            password=given.password,
            code=given.otp,
            source_ip=_client_ip(request),
            now=time.time(),
        )
    if not outcome.ok:
        async with ctx.write_txn():
            await ctx.perimeter.audit_row(
                request,
                principal,
                action,
                "denied",
                object_type=object_type,
                object_id=object_id,
                details=outcome.audit(),
            )
            await ctx.store.commit()  # durable although the request is refused
        raise HTTPException(status_code=403, detail=stepup.refusal(outcome))
    return outcome

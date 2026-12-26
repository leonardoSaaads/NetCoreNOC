"""An emergency sign-in, told to every administrator at once (ADR #574).

On an appliance whose people sign in through the identity provider, the super admin's password is
for the day the provider does not answer. Used on any other day it is the first thing an attacker
would do, so a use is never quiet: its audit action is its own (`login.emergency`), the bell shows
it for a day (`engine/operate/availability.py`), and each admin with an address gets an email —
the super admin included, who is the one person able to say "that was not me".
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

from netcorenoc.api.core.context import AppContext
from netcorenoc.crosscutting.mailing import mail

log = logging.getLogger("netcorenoc")

SUBJECT = "NetCoreNOC: emergency sign-in"
_SENDING: set[asyncio.Task[None]] = set()


def _body(username: str, source_ip: str, now: float) -> str:
    when = datetime.fromtimestamp(now, UTC).strftime("%Y-%m-%d %H:%M UTC")
    return (
        f"The super admin '{username}' signed in to NetCoreNOC with a password, from {source_ip} "
        f"at {when}.\n\nEveryone else signs in through your organization, so this is meant for a "
        "day when that does not work.\n\nIf nobody expected it: change that password, reset its "
        "authenticator, and read Administer -> Audit for what was done since.\n"
    )


async def _send(config: mail.MailConfig, to: list[str], body: str) -> None:
    for address in to:
        try:
            message = mail.compose(config, address, SUBJECT, body)
            await asyncio.to_thread(mail.send, config, message)
        except mail.MailError as exc:
            log.warning("the emergency sign-in was not emailed to an administrator: %s", exc)


async def tell_the_admins(ctx: AppContext, username: str, source_ip: str, now: float) -> None:
    """Log it, and email it from a background task: the sign-in does not wait for a mail server."""
    log.warning("emergency sign-in: %r used a password from %s", username, source_ip)
    async with ctx.store.reading():
        config = mail.from_document(await ctx.store.get_meta(mail.META_KEY))
        people = await ctx.store.list_users()
    to = [str(p["email"]) for p in people if _is_told(p)]
    if not config.enabled or not to:
        return
    task = asyncio.create_task(_send(config, to, _body(username, source_ip, now)))
    _SENDING.add(task)
    task.add_done_callback(_SENDING.discard)


def _is_told(person: dict[str, object]) -> bool:
    return bool(person["email"]) and person["role"] == "admin" and not person["disabled"]

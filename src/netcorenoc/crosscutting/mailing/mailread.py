"""Settings → Email's inbox: where replies to what the appliance's own server sent are read (#549).

A customer update leaves through the customer's own mailbox when it has one (ADR #481), else
through the appliance's server — Settings → Email. Until ADR #549 that server only sent: a reply
to an update it carried went to a mailbox nobody read, and never reached the case. The owner's
words: "quando eu respondo o email (reply), não é identificado pelo sistema".

Now Settings → Email may also name the **IMAP server of the same account**: the same login — the
address and app password, or the Microsoft sign-in — reads its INBOX. Because that mailbox is
often a person's own, only the headers of a new message are read first, and only a message that
names a case (the tag in its subject, or a reference to a message the appliance sent) is fetched
whole (`custmail.names_a_case`); nothing is changed in the mailbox, and a message that names no
case, or comes from an address no customer of that case registered, is passed over unrecorded.

Two `meta` documents, neither secret: :data:`META_KEY` (where to read) and :data:`STATE_KEY`
(where the last read stopped, when, and what went wrong).
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from netcorenoc.crosscutting.mailing import inbox
from netcorenoc.crosscutting.mailing.mail import MailConfig

__all__ = [
    "IMAP_HOSTS",
    "META_KEY",
    "STATE_KEY",
    "ReadConfig",
    "ReadState",
    "from_document",
    "mailbox",
    "problems",
    "state_from",
    "state_to",
    "to_document",
]

META_KEY = "config.email.inbox"
STATE_KEY = "state.email.inbox"
SECURITY_MODES = ("tls", "starttls")
#: Where each provider's mail is read (IMAPS, 993). The sending-only services have none.
IMAP_HOSTS = {
    "gmail": "imap.gmail.com",
    "outlook": "outlook.office365.com",
    "microsoft": "outlook.office365.com",
    "yahoo": "imap.mail.yahoo.com",
    "icloud": "imap.mail.me.com",
    "zoho": "imap.zoho.com",
}
_HOST = re.compile(r"^[A-Za-z0-9.-]{1,253}$")


@dataclass(frozen=True)
class ReadConfig:
    """The IMAP side of Settings → Email. An empty ``host`` reads nothing."""

    host: str = ""
    port: int = 993
    security: str = "tls"


@dataclass(frozen=True)
class ReadState:
    """Where the last read of the appliance's inbox stopped, and how it went."""

    cursor: inbox.Cursor = field(default_factory=inbox.Cursor)
    polled_at: float | None = None
    error: str = ""
    posted: int = 0


def problems(config: ReadConfig) -> list[str]:
    if not config.host:
        return []
    found: list[str] = []
    if not _HOST.match(config.host):
        found.append("the IMAP server must be a host name, for example imap.gmail.com")
    if not 1 <= config.port <= 65535:
        found.append("the IMAP port must be between 1 and 65535")
    if config.security not in SECURITY_MODES:
        found.append("IMAP security is SSL/TLS (993) or STARTTLS (143)")
    return found


def to_document(config: ReadConfig) -> str:
    return json.dumps({"version": 1, **asdict(config)}, sort_keys=True, separators=(",", ":"))


def from_document(text: str | None) -> ReadConfig:
    """The stored inbox, or none. A document that does not read is no inbox."""
    if not text:
        return ReadConfig()
    try:
        raw = json.loads(text)
        config = ReadConfig(**{k: raw[k] for k in ReadConfig.__dataclass_fields__ if k in raw})
    except ValueError, TypeError:
        return ReadConfig()
    return ReadConfig() if problems(config) else config


def mailbox(sender: MailConfig, config: ReadConfig) -> inbox.Mailbox | None:
    """The inbox to read with Settings → Email's own login — or None: no IMAP server, email off,
    or no way to sign in."""
    if not (config.host and sender.enabled and sender.host):
        return None
    oauth = sender.auth == "oauth"
    if oauth and not sender.signed_in:
        return None
    if not oauth and not sender.has_password:
        return None
    return inbox.Mailbox(
        host=config.host,
        port=config.port,
        security=config.security,
        username=sender.username or sender.sender,
        password="" if oauth else sender.effective_password,
        oauth_client_id=sender.oauth_client_id if oauth else "",
        oauth_tenant=sender.oauth_tenant,
        oauth_refresh=sender.oauth_refresh if oauth else "",
    )


def state_to(state: ReadState) -> str:
    return json.dumps(
        {
            "box": state.cursor.box,
            "validity": state.cursor.validity,
            "uid": state.cursor.uid,
            "polled_at": state.polled_at,
            "error": state.error[:500],
            "posted": state.posted,
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def state_from(text: str | None) -> ReadState:
    if not text:
        return ReadState()
    try:
        raw: dict[str, Any] = json.loads(text)
        cursor = inbox.Cursor(str(raw["box"]), int(raw["validity"]), int(raw["uid"]))
        polled = raw.get("polled_at")
        return ReadState(
            cursor,
            float(polled) if polled is not None else None,
            str(raw.get("error") or ""),
            int(raw.get("posted") or 0),
        )
    except ValueError, TypeError, KeyError:
        return ReadState()

"""Incoming email: a mailbox read for replies to the customer updates (ADRs #481, #549).

The standard library's `imaplib` and `ssl` do the work, so this adds no dependency. Reading is
blocking I/O and is only ever called through `asyncio.to_thread` — never on the event loop, never
on the trap path.

What a read does, and why each limit is there:

* **TLS only** — IMAPS (implicit TLS) or STARTTLS, the certificate verified. A mailbox password
  crosses the network to log in, and the messages are the customer's; there is no plain mode.
* **New messages by UID, never by the unread flag** (ADR #549). Until then a pass searched
  ``UNSEEN``, so a reply a person opened in the mailbox before the next pass — within a minute —
  was never read. Now a :class:`Cursor` keeps the mailbox's ``UIDVALIDITY`` and the last UID
  examined, and a pass asks for the UIDs after it, as RFC 9051 §2.3.1.1 and RFC 4549 §4.3 have a
  client synchronise. A cursor that belongs to another mailbox or another ``UIDVALIDITY`` starts
  again from the messages of the last :data:`FIRST_LOOK_DAYS` days; the Message-ID, recorded
  with every message taken, keeps one from being posted twice.
* **INBOX is opened read-only** (``EXAMINE``): the appliance changes nothing in the mailbox — no
  flag, no move — so the people who read it see what they always saw.
* **At most ``limit`` messages per read**, oldest first, and at most ``scan`` UIDs examined: a
  mailbox with a backlog is drained a little each pass rather than in one long hold.
* **Only the messages ``wanted``**, when asked: the appliance's own mailbox (Settings → Email) is
  often a person's, so only its headers are read first, and a message that names no case is never
  fetched whole.
* **At most :data:`MAX_BYTES` of each message**, fetched with ``BODY.PEEK[]``. A reply's text is
  near the top; an attachment is not read.
"""

from __future__ import annotations

import hashlib
import imaplib
import ssl
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field

from netcorenoc.crosscutting.mailing import mailauth

__all__ = ["MAX_BYTES", "Batch", "Cursor", "InboxError", "Mailbox", "check", "fetch_new"]

#: The most of one message read: enough for a reply and its headers, never an attachment.
MAX_BYTES = 256 * 1024
TIMEOUT_S = 20.0
SECURITY_MODES = ("tls", "starttls")
#: How far back a mailbox read for the first time (or whose UIDs were renumbered) is looked at.
FIRST_LOOK_DAYS = 7
#: The headers a ``wanted`` test sees before a message is fetched whole.
HEADERS = "(BODY.PEEK[HEADER.FIELDS (SUBJECT IN-REPLY-TO REFERENCES)])"
#: IMAP's dates are English whatever the locale (RFC 9051 §9, ``date-month``).
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class InboxError(Exception):
    """A read that failed, in a sentence an admin can act on — never a stack trace or a password."""


@dataclass(frozen=True)
class Mailbox:
    host: str
    port: int
    security: str  # "tls" (IMAPS) or "starttls"
    username: str
    password: str
    timeout_s: float = TIMEOUT_S
    #: ADR #510: a mailbox signed in with Microsoft — its registration and refresh token.
    oauth_client_id: str = ""
    oauth_tenant: str = "consumers"
    oauth_refresh: str = ""

    @property
    def identity(self) -> str:
        """Which mailbox this is — server, port and account — as a digest: a cursor kept for one
        mailbox is never applied to another, and no address is stored in plain text for it."""
        text = f"{self.host.lower()}:{self.port}/{self.username.lower()}"
        return hashlib.sha256(text.encode()).hexdigest()[:32]


@dataclass(frozen=True)
class Cursor:
    """Where the last read stopped: the mailbox (:attr:`Mailbox.identity`), its UIDVALIDITY and
    the last UID examined. The default is a mailbox never read."""

    box: str = ""
    validity: int = 0
    uid: int = 0


@dataclass(frozen=True)
class Batch:
    """One read: the messages taken, where the next read starts, and how many were passed over."""

    messages: list[bytes] = field(default_factory=list)
    cursor: Cursor = Cursor()
    skipped: int = 0


def _connect(box: Mailbox) -> imaplib.IMAP4:
    context = ssl.create_default_context()
    if box.security == "tls":
        return imaplib.IMAP4_SSL(box.host, box.port, ssl_context=context, timeout=box.timeout_s)
    if box.security == "starttls":
        client = imaplib.IMAP4(box.host, box.port, timeout=box.timeout_s)
        client.starttls(ssl_context=context)
        return client
    raise InboxError(f"security: one of {', '.join(SECURITY_MODES)}")


def _login(client: imaplib.IMAP4, box: Mailbox) -> None:
    """A password, or Microsoft's sign-in as XOAUTH2 (ADR #510)."""
    try:
        if box.oauth_refresh:
            token = mailauth.access_token(box.oauth_client_id, box.oauth_tenant, box.oauth_refresh)
            raw = f"user={box.username}\x01auth=Bearer {token}\x01\x01".encode()
            client.authenticate("XOAUTH2", lambda _challenge: raw)
        else:
            client.login(box.username, box.password)
    except mailauth.AuthError as exc:
        raise InboxError(f"Microsoft sign-in: {exc}") from exc
    except imaplib.IMAP4.error as exc:
        said = str(exc)
        if "basic" in said.lower() or "AUTHENTICATE failed" in said:
            raise InboxError(
                "the server refused the login. Outlook.com and Hotmail accept only Microsoft's "
                "sign-in now: choose Outlook.com and Sign in with Microsoft."
            ) from exc
        raise InboxError(
            "the server refused the username or password. Gmail, Microsoft 365 and Yahoo "
            "need an app password rather than the account's own."
        ) from exc


def check(box: Mailbox) -> None:
    """Sign in and open INBOX, reading nothing — the wizard's test (ADR #510). Blocking."""
    client = _open(box)
    try:
        _login(client, box)
        status, _ = client.select("INBOX", readonly=True)
        if status != "OK":
            raise InboxError("the mailbox has no INBOX this account may open")
    except InboxError:
        raise
    except (OSError, imaplib.IMAP4.error) as exc:
        raise InboxError(f"reading {box.host}:{box.port} failed: {exc}") from exc
    finally:
        with suppress(Exception):
            client.logout()


def _open(box: Mailbox) -> imaplib.IMAP4:
    try:
        return _connect(box)
    except InboxError:
        raise
    except ssl.SSLError as exc:
        raise InboxError(
            f"the TLS handshake with {box.host}:{box.port} failed ({exc.reason or exc}). 993 is "
            "IMAPS; 143 is STARTTLS."
        ) from exc
    except TimeoutError as exc:
        raise InboxError(f"no answer from {box.host}:{box.port} within the timeout") from exc
    except (OSError, imaplib.IMAP4.error) as exc:
        raise InboxError(f"could not reach {box.host}:{box.port}: {exc}") from exc


def _since(days: int) -> str:
    day = time.gmtime(time.time() - days * 86400)
    return f"{day.tm_mday:02d}-{_MONTHS[day.tm_mon - 1]}-{day.tm_year}"


def _validity(client: imaplib.IMAP4) -> int:
    _name, data = client.response("UIDVALIDITY")
    try:
        return int((data or [b"0"])[0] or 0)
    except ValueError:
        return 0


def _part(parts: list[object] | None) -> bytes | None:
    return next((bytes(p[1]) for p in parts or () if isinstance(p, tuple)), None)


def fetch_new(
    box: Mailbox,
    cursor: Cursor,
    *,
    limit: int = 20,
    scan: int = 500,
    wanted: Callable[[bytes], bool] | None = None,
) -> Batch:
    """The messages of INBOX after ``cursor``, oldest first, and where the next read starts.
    ``wanted``, given the headers of :data:`HEADERS`, says whether a message is fetched whole.
    Nothing in the mailbox is changed. **Blocking**: call through `asyncio.to_thread`. Raises
    InboxError."""
    client = _open(box)
    try:
        _login(client, box)
        status, _ = client.select("INBOX", readonly=True)
        if status != "OK":
            raise InboxError("the mailbox has no INBOX this account may open")
        here = Cursor(box.identity, _validity(client), 0)
        if (cursor.box, cursor.validity) == (here.box, here.validity) and cursor.box:
            here = cursor
            status, found = client.uid("SEARCH", f"UID {cursor.uid + 1}:*")
        else:
            status, found = client.uid("SEARCH", "SINCE", _since(FIRST_LOOK_DAYS))
        if status != "OK":
            raise InboxError("the server refused the search for new messages")
        # "UID n:*" names the last message even when its UID is below n (RFC 9051 §6.4.8).
        uids = sorted(int(u) for u in (found[0] or b"").split() if int(u) > here.uid)[:scan]
        messages: list[bytes] = []
        last, skipped = here.uid, 0
        for uid in uids:
            # A refused fetch ends the pass where it stands, so the next one tries that message
            # again; a message gone since the search answers OK with nothing and is passed over.
            if wanted is not None:
                status, parts = client.uid("FETCH", str(uid), HEADERS)
                if status != "OK":
                    break
                head = _part(parts)
                if head is None or not wanted(head):
                    last, skipped = uid, skipped + 1
                    continue
            if len(messages) >= max(0, limit):
                break
            status, parts = client.uid("FETCH", str(uid), f"(BODY.PEEK[]<0.{MAX_BYTES}>)")
            if status != "OK":
                break
            raw = _part(parts)
            if raw is not None:
                messages.append(raw)
            last = uid
        return Batch(messages, Cursor(here.box, here.validity, last), skipped)
    except InboxError:
        raise
    except TimeoutError as exc:
        raise InboxError(f"{box.host}:{box.port} stopped answering") from exc
    except (OSError, imaplib.IMAP4.error) as exc:
        raise InboxError(f"reading {box.host}:{box.port} failed: {exc}") from exc
    finally:
        with suppress(Exception):
            client.logout()

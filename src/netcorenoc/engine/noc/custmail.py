"""A customer's email: the customer update written to it, and its replies read back (ADR #481).

Pure: no network, no store. `mail_loop.py` sends and reads; this decides what a message says, how a
reply finds its case, and what of a reply reaches the case's feed.

**Sending.** The update goes to the customer's recipients (and copies), from its sender, with the
case's tag in the subject — ``[NetCoreNOC #123] Fibre span down …`` — and a Message-ID the appliance
keeps, so a reply can be matched to the case two ways: by ``In-Reply-To``/``References`` naming a
message it sent, or by the tag in the subject when a mail client dropped the headers.

**Reading.** A reply is evidence of what the customer said, and untrusted text: only its plain text
is kept (an HTML-only message is reduced to text), the quoted history below it is cut, and it is
bounded. Whether it is posted at all is the caller's: the sender must be an address the customer
registered, and an automatic reply (an out-of-office) is never posted.
"""

from __future__ import annotations

import hashlib
import html
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from email import message_from_bytes, policy
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid, parseaddr
from typing import Any

from netcorenoc.crosscutting.mailing import inbox, mail
from netcorenoc.engine.noc import feed

__all__ = [
    "MAX_REPLY",
    "Reply",
    "addresses",
    "compose",
    "compose_update",
    "mailbox",
    "match",
    "message_id",
    "names_a_case",
    "parse",
    "post_body",
    "reply_recipients",
    "reply_subject",
    "smtp_config",
    "strip_quoted",
    "subject_for",
    "tagged",
]

#: The most of a reply that reaches the feed (a post holds 8 000 characters).
MAX_REPLY = 6000
_TAG = re.compile(r"\[NetCoreNOC #(\d{1,12})\]")
_REF = re.compile(r"<[^<>\s]{1,900}>")
#: ADR #549: the mark in the Message-IDs the appliance writes, so a reply's ``References`` says it
#: answers the appliance before the store is asked.
_MARK = "netcorenoc"
_OURS = re.compile(r"\." + _MARK + r"@", re.IGNORECASE)
#: Where a mail client starts quoting what it answers — English, Portuguese and Spanish clients,
#: and Outlook's rule of underscores above its ``From:`` block (ADR #549).
_QUOTE_HEAD = re.compile(
    r"^(On .{1,200} wrote:|Em .{1,200} escreveu:|El .{1,200} escribió:|"
    r"-{2,}\s*(Original Message|Mensagem original|Mensaje original)\s*-{2,}|_{10,}|"
    r"(From|De):\s.{1,300})\s*$",
    re.IGNORECASE,
)


def message_id(sender: str) -> str:
    """A Message-ID for a message the appliance sends: the sender's domain, and the mark."""
    return make_msgid(idstring=_MARK, domain=sender.rsplit("@", 1)[-1])


def names_a_case(headers: bytes) -> bool:
    """Whether a message's headers (`inbox.HEADERS`) point at a case — the tag in its subject,
    or a reference to a message the appliance wrote — so that it is worth reading whole."""
    message = message_from_bytes(headers, policy=policy.default)
    refs = f"{message.get('References', '') or ''} {message.get('In-Reply-To', '') or ''}"
    return bool(_TAG.search(str(message.get("Subject", "") or "")) or _OURS.search(refs))


_SECURITY = {"STARTTLS": "starttls", "SMTPS": "tls", "plain": "none"}
_IMAP_SECURITY = {"IMAPS": "tls", "STARTTLS": "starttls"}


def addresses(text: str) -> list[str]:
    """The valid addresses in a list typed by a person (commas, semicolons or spaces), in order,
    each once. An invalid one is dropped here and refused by the route that stores the list."""
    out: list[str] = []
    for part in re.split(r"[,;\s]+", text or ""):
        address = part.strip().strip("<>")
        if address and mail.valid_address(address) and address.lower() not in map(str.lower, out):
            out.append(address)
    return out


def subject_for(sid: int, title: str) -> str:
    return f"[NetCoreNOC #{sid}] {(title or 'Case update').strip()}"[:200]


def compose_update(
    case: Mapping[str, Any],
    *,
    sender: str,
    sender_name: str,
    to: Iterable[str],
    cc: Iterable[str] = (),
) -> EmailMessage:
    """The customer update as an email. Headers go through `email`'s policy, which refuses
    injection; the Message-ID is the appliance's own, kept to match replies."""
    sid = int(case["situation_id"])
    message = EmailMessage()
    message["From"] = formataddr((sender_name or "NetCoreNOC", sender))
    message["To"] = ", ".join(to)
    copies = list(cc)
    if copies:
        message["Cc"] = ", ".join(copies)
    message["Subject"] = subject_for(sid, str(case.get("title") or ""))
    message["Date"] = formatdate(localtime=False)
    message["Message-ID"] = message_id(sender)
    message["X-NetCoreNOC-Case"] = str(sid)
    message.set_content(
        f"{feed.customer_update(case)}\n\n"
        f"-- \nReply to this email to answer the NOC: your reply is added to case #{sid}. "
        f"Please keep [NetCoreNOC #{sid}] in the subject.\n"
    )
    return message


def tagged(sid: int, subject: str) -> str:
    """The subject with the case's tag, added once: how a reply finds its case without headers."""
    subject = " ".join((subject or "").split())[:180]
    return subject if _TAG.search(subject) else f"[NetCoreNOC #{sid}] {subject or 'Case update'}"


def reply_subject(sid: int, subject: str) -> str:
    """``Re: …`` once, whatever the original said."""
    bare = re.sub(r"^\s*((re|res|aw|sv|fw|fwd|enc)\s*:\s*)+", "", subject or "", flags=re.I)
    return tagged(sid, f"Re: {bare.strip()}")


def reply_recipients(
    original: Mapping[str, Any], ours: Iterable[str], *, everyone: bool
) -> tuple[list[str], list[str]]:
    """(To, Cc) for answering a message. Reply: who wrote it — or, for one the NOC sent, the
    same To. Reply all adds everyone else it went to and was copied to, never our own address."""
    mine = {a.lower() for a in ours}
    sender = str(original.get("sender") or "").lower()
    sent_to = addresses(str(original.get("recipients") or ""))
    copied = addresses(str(original.get("cc") or ""))
    if original.get("direction") == "in" and sender:
        to = [sender]
        rest = sent_to + copied
    else:
        to, rest = sent_to, copied
    to = [a for a in to if a.lower() not in mine]
    cc = [a for a in rest if a.lower() not in mine and a.lower() not in map(str.lower, to)]
    return to, (cc if everyone else [])


def update_recipients(
    to: list[str],
    cc: list[str],
    subject: str,
    settings: Mapping[str, Any] | None,
    parties: Mapping[str, set[str]],
    fresh_subject: str,
) -> tuple[list[str], list[str], str]:
    """(To, Cc, subject) for the customer update (ADR #521): the recipients the customer set for
    its updates; else those of the case's last message, without a provider or a vendor in the
    customer's workbook; else its own people. The lab's agent sent the customer's answer to the
    carrier, because the last message was the carrier's ticket."""
    outside = parties.get("provider", set()) | parties.get("vendor", set())
    if settings and addresses(str(settings.get("recipients") or "")):
        return (
            addresses(str(settings["recipients"])),
            addresses(str(settings.get("cc") or "")),
            fresh_subject,
        )
    kept = [a for a in to if a.lower() not in outside]
    if kept:
        return kept, [a for a in cc if a.lower() not in outside], subject
    return sorted(parties.get("customer", set())), [], fresh_subject


def compose(
    sid: int,
    *,
    sender: str,
    sender_name: str,
    to: Iterable[str],
    cc: Iterable[str] = (),
    bcc: Iterable[str] = (),
    subject: str,
    text: str,
    html_body: str,
    in_reply_to: str = "",
    refs: Iterable[str] = (),
) -> EmailMessage:
    """An email written on a case (ADR #500): text and HTML parts, the case's tag in the subject,
    threaded under the message it answers. Bcc is an envelope recipient only: it is passed to the
    send, never written into a header anyone receives."""
    message = EmailMessage()
    message["From"] = formataddr((sender_name or "NetCoreNOC", sender))
    message["To"] = ", ".join(to)
    copies = list(cc)
    if copies:
        message["Cc"] = ", ".join(copies)
    message["Subject"] = tagged(sid, subject)
    message["Date"] = formatdate(localtime=False)
    message["Message-ID"] = message_id(sender)
    message["X-NetCoreNOC-Case"] = str(sid)
    chain = list(dict.fromkeys(r for r in refs if r))[-20:]
    if in_reply_to:
        message["In-Reply-To"] = in_reply_to
        chain = [*chain, in_reply_to] if in_reply_to not in chain else chain
    if chain:
        message["References"] = " ".join(chain)
    del bcc  # the caller hands blind copies to the envelope (`mail.send(..., extra=...)`)
    message.set_content(text)
    message.add_alternative(html_body, subtype="html")
    return message


@dataclass(frozen=True)
class Reply:
    message_id: str
    sender: str
    subject: str
    refs: tuple[str, ...]
    text: str
    automatic: bool
    to: str = ""
    cc: str = ""
    sender_name: str = ""


def _text_of(message: Any) -> str:
    body = message.get_body(preferencelist=("plain", "html"))
    if body is None:
        return ""
    try:
        content = str(body.get_content())
    except LookupError, ValueError:
        return ""
    if body.get_content_type() == "text/html":
        content = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", content)
        content = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", content)
        content = html.unescape(re.sub(r"<[^>]{0,2000}>", " ", content))
    return content


def parse(raw: bytes) -> Reply:
    """A message as the NOC reads it. Never raises on a malformed message: what cannot be read
    is empty, and a message with no Message-ID gets one derived from its bytes."""
    message = message_from_bytes(raw, policy=policy.default)
    found = _REF.findall(str(message.get("Message-ID", "") or ""))
    message_id = found[0] if found else f"<{hashlib.sha256(raw).hexdigest()}@netcorenoc.invalid>"
    # The chain oldest first, each once (ADR #505: the lab's reply listed its parent twice, as
    # `References` names it and `In-Reply-To` repeats it); the parent last, as a reply reads it.
    refs = list(
        dict.fromkeys(
            [
                *_REF.findall(str(message.get("References", "") or "")),
                *_REF.findall(str(message.get("In-Reply-To", "") or "")),
            ]
        )
    )
    auto = str(message.get("Auto-Submitted", "no") or "no").strip().lower() != "no"
    auto = auto or bool(message.get("X-Autoreply") or message.get("X-Autorespond"))
    auto = auto or str(message.get("Precedence", "")).strip().lower() in ("auto_reply", "bulk")
    name, address = parseaddr(str(message.get("From", "") or ""))
    return Reply(
        message_id=message_id,
        sender=address.strip().lower(),
        subject=str(message.get("Subject", "") or "")[:998],
        refs=tuple(refs[-20:]),
        text=strip_quoted(_text_of(message))[:MAX_REPLY],
        automatic=auto,
        to=", ".join(addresses(str(message.get("To", "") or "")))[:4000],
        cc=", ".join(addresses(str(message.get("Cc", "") or "")))[:4000],
        sender_name=" ".join(str(name).split())[:200],
    )


def strip_quoted(text: str) -> str:
    """The reply without the history it quotes: lines from the first quote header on, and every
    line that starts with ``>``, are cut; blank runs collapse."""
    kept: list[str] = []
    lines = (text or "").replace("\r\n", "\n").split("\n")
    for at, line in enumerate(lines):
        # Gmail folds a long "On …, NetCoreNOC <noc@…> wrote:" over two lines.
        joined = f"{line.strip()} {lines[at + 1].strip()}" if at + 1 < len(lines) else ""
        if _QUOTE_HEAD.match(line.strip()) or (joined and _QUOTE_HEAD.match(joined)):
            break
        if line.lstrip().startswith(">"):
            continue
        kept.append(line.rstrip())
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()
    return out


def match(reply: Reply, sent_case: int | None) -> int | None:
    """The case a reply answers: the one whose message it references (``sent_case``, looked up by
    the caller), else the tag in its subject."""
    if sent_case is not None:
        return sent_case
    found = _TAG.search(reply.subject)
    return int(found.group(1)) if found else None


#: How the feed names who an email came from, by the party kind of its sender's workbook entry.
_FROM = {"provider": "{party}, the carrier", "vendor": "{party}, the vendor", "other": "{party}"}


def sender_label(party: tuple[str, str] | None) -> str:
    """ "the customer" — or, for an address the workbook gives a carrier or a vendor, that party
    (ADR #521): the lab's agent read "Email from the customer" over Zayo's repair report."""
    if party is None or party[1] not in _FROM:
        return "the customer"
    return _FROM[party[1]].format(party=party[0])


def post_body(reply: Reply, sender: str = "the customer") -> str:
    """What the case's feed shows of a reply; ``sender`` is `sender_label`'s."""
    head = f"Email from {sender} ({reply.sender}) — {reply.subject.strip() or '(no subject)'}"
    return f"{head}\n\n{reply.text or '(the message had no readable text)'}"[:7900]


def smtp_config(
    secret: Mapping[str, Any], fields: Mapping[str, str], *, sender: str, sender_name: str
) -> mail.MailConfig:
    """A customer's SMTP credential as the sender `mail.send` takes; its password is passed to
    the send itself, never kept in the configuration."""
    return mail.MailConfig(
        enabled=True,
        host=str(secret["host"]),
        port=int(secret["port"]),
        security=_SECURITY.get(str(secret["protocol_version"]), "starttls"),
        username=str(fields.get("username") or ""),
        sender=sender or str(fields.get("username") or ""),
        sender_name=sender_name or "NetCoreNOC",
        # ADR #510: a mailbox signed in with Microsoft sends with its refresh token, as XOAUTH2.
        auth="oauth" if fields.get("oauth_refresh") else "password",
        oauth_client_id=str(fields.get("oauth_client_id") or ""),
        oauth_tenant=str(fields.get("oauth_tenant") or "consumers"),
        oauth_refresh=str(fields.get("oauth_refresh") or ""),
    )


def mailbox(secret: Mapping[str, Any], fields: Mapping[str, str]) -> inbox.Mailbox:
    """A customer's IMAP credential as the mailbox `inbox.fetch_new` reads."""
    return inbox.Mailbox(
        host=str(secret["host"]),
        port=int(secret["port"]),
        security=_IMAP_SECURITY.get(str(secret["protocol_version"]), "tls"),
        username=str(fields.get("username") or ""),
        password=str(fields.get("password") or ""),
        oauth_client_id=str(fields.get("oauth_client_id") or ""),
        oauth_tenant=str(fields.get("oauth_tenant") or "consumers"),
        oauth_refresh=str(fields.get("oauth_refresh") or ""),
    )

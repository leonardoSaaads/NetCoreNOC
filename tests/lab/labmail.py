"""A lab mail system: SMTP that keeps what the NOC sends, IMAP that serves the replies to it.

The CaboHOC lab's mailbox, ``noc@cabohoc.example``, sends a case's email through this SMTP and reads
the answers through this IMAP — the two halves of a real provider, on loopback. The appliance reads
a mailbox only over TLS, so IMAP and SMTP are also served with implicit TLS (IMAPS 1993, SMTPS
2465) under a lab CA made on first start (``state/labmail/tls/ca.pem``: give it to the appliance
as ``SSL_CERT_FILE``). A
message to an address of the lab's own domain is delivered to that address's inbox; one to anyone
else (``repairs@zayo.example``) is kept as sent, for the person playing that party to read and
answer with ``reply``. Development tooling: never shipped, never imported by the product.

    python tests/lab/labmail.py serve --user noc@cabohoc.example --password 'Cbh-Mail-2026!'
    python tests/lab/labmail.py list --to repairs@zayo.example
    python tests/lab/labmail.py show 3
    python tests/lab/labmail.py reply 3 --sender 'Zayo Repair Desk <repairs@zayo.example>' --body-file r.txt

SMTP on 127.0.0.1:2525 and 2465 (TLS) (AUTH PLAIN/LOGIN), IMAP on 127.0.0.1:1143 and 1993 (TLS)
(LOGIN; SELECT/EXAMINE, UID SEARCH by UID range, UID FETCH of a message or its headers, UID STORE) —
the subset `crosscutting/mailing/inbox.py` uses (ADR #549).
"""

from __future__ import annotations

import argparse
import base64
import email
import email.policy
import email.utils
import json
import os
import re
import socketserver
import ssl
import sys
import threading
import time
from email.message import EmailMessage
from pathlib import Path
from typing import Any

STATE = Path(__file__).resolve().parent / "state" / "labmail"
LOCAL_DOMAIN = "cabohoc.example"
_LOCK = threading.Lock()


def _messages() -> list[dict[str, Any]]:
    out = []
    for path in sorted((STATE / "messages").glob("*.json"), key=lambda p: int(p.stem)):
        out.append(json.loads(path.read_text(encoding="utf-8")))
    return out


def store(raw: bytes, mail_from: str, rcpts: list[str], *, inbound: bool) -> dict[str, Any]:
    """Keep one message; deliver it to the local recipients' inboxes."""
    with _LOCK:
        folder = STATE / "messages"
        folder.mkdir(parents=True, exist_ok=True)
        number = 1 + max((int(p.stem) for p in folder.glob("*.json")), default=0)
        parsed = email.message_from_bytes(raw, policy=email.policy.default)
        entry = {
            "id": number,
            "at": time.time(),
            "from": str(parsed.get("From", mail_from)),
            "to": rcpts,
            "subject": str(parsed.get("Subject", "")),
            "message_id": str(parsed.get("Message-ID", "")),
            "inbound": inbound,
            "local": [r for r in rcpts if r.lower().endswith("@" + LOCAL_DOMAIN)],
            "seen": [],
            "raw": base64.b64encode(raw).decode("ascii"),
        }
        (folder / f"{number}.json").write_text(json.dumps(entry, indent=1), encoding="utf-8")
        return entry


def _mark_seen(number: int, user: str) -> None:
    with _LOCK:
        path = STATE / "messages" / f"{number}.json"
        entry = json.loads(path.read_text(encoding="utf-8"))
        if user not in entry["seen"]:
            entry["seen"].append(user)
        path.write_text(json.dumps(entry, indent=1), encoding="utf-8")


def inbox(user: str) -> list[dict[str, Any]]:
    return [m for m in _messages() if user.lower() in [r.lower() for r in m["local"]]]


# -- SMTP -------------------------------------------------------------------------------------------


class _Smtp(socketserver.StreamRequestHandler):
    user = ""
    password = ""

    def say(self, line: str) -> None:
        self.wfile.write((line + "\r\n").encode())

    def handle(self) -> None:
        self.say("220 mail.cabohoc.example ESMTP lab")
        mail_from, authed = "", False
        rcpts: list[str] = []
        while True:
            line = self.rfile.readline()
            if not line:
                return
            text = line.decode("utf-8", "replace").rstrip("\r\n")
            verb = text.split(" ", 1)[0].upper()
            if verb in ("EHLO", "HELO"):
                self.say("250-mail.cabohoc.example\r\n250-AUTH PLAIN LOGIN\r\n250 8BITMIME")
            elif verb == "AUTH":
                parts = text.split()
                if parts[1].upper() == "PLAIN":
                    blob = parts[2] if len(parts) > 2 else self._ask("334 ")
                    _, user, password = base64.b64decode(blob).decode().split("\x00")
                else:
                    user = base64.b64decode(self._ask("334 VXNlcm5hbWU6")).decode()
                    password = base64.b64decode(self._ask("334 UGFzc3dvcmQ6")).decode()
                authed = user == self.user and password == self.password
                self.say(
                    "235 2.7.0 Authentication successful"
                    if authed
                    else "535 5.7.8 Authentication credentials invalid"
                )
            elif verb == "MAIL":
                if not authed:
                    self.say("530 5.7.0 Authentication required")
                    continue
                mail_from, rcpts = text[10:].strip(" <>"), []
                self.say("250 OK")
            elif verb == "RCPT":
                rcpts.append(text[8:].strip(" <>"))
                self.say("250 OK")
            elif verb == "DATA":
                self.say("354 End data with <CR><LF>.<CR><LF>")
                body = bytearray()
                while True:
                    chunk = self.rfile.readline()
                    if chunk in (b".\r\n", b".\n", b""):
                        break
                    body += chunk[1:] if chunk.startswith(b"..") else chunk
                entry = store(bytes(body), mail_from, rcpts, inbound=False)
                sys.stdout.write(
                    f"MAIL #{entry['id']} {mail_from} -> {', '.join(rcpts)}: {entry['subject']}\n"
                )
                sys.stdout.flush()
                self.say("250 OK queued")
            elif verb in ("RSET", "NOOP"):
                self.say("250 OK")
            elif verb == "QUIT":
                self.say("221 Bye")
                return
            else:
                self.say("502 Command not implemented")

    def _ask(self, prompt: str) -> str:
        self.say(prompt)
        return self.rfile.readline().decode().strip()


# -- IMAP -------------------------------------------------------------------------------------------


class _Imap(socketserver.StreamRequestHandler):
    user = ""
    password = ""

    def say(self, data: str | bytes) -> None:
        self.wfile.write(data if isinstance(data, bytes) else (data + "\r\n").encode())

    def handle(self) -> None:
        self.say("* OK [CAPABILITY IMAP4rev1] lab IMAP ready")
        who = None
        while True:
            line = self.rfile.readline()
            if not line:
                return
            text = line.decode("utf-8", "replace").rstrip("\r\n")
            tag, _, rest = text.partition(" ")
            verb, _, args = rest.partition(" ")
            verb = verb.upper()
            if verb == "CAPABILITY":
                self.say("* CAPABILITY IMAP4rev1")
                self.say(f"{tag} OK CAPABILITY completed")
            elif verb == "LOGIN":
                user, password = [a.strip('"') for a in re.findall(r'"[^"]*"|\S+', args)][:2]
                if user == self.user and password == self.password:
                    who = user
                    self.say(f"{tag} OK LOGIN completed")
                else:
                    self.say(f"{tag} NO [AUTHENTICATIONFAILED] Invalid credentials")
            elif verb in ("SELECT", "EXAMINE"):
                if who is None:
                    self.say(f"{tag} BAD not authenticated")
                    continue
                count = len(inbox(who))
                self.say(f"* {count} EXISTS")
                self.say("* 0 RECENT")
                self.say("* OK [UIDVALIDITY 1] UIDs valid")
                self.say(
                    f"{tag} OK [{'READ-ONLY' if verb == 'EXAMINE' else 'READ-WRITE'}] {verb} completed"
                )
            elif verb == "UID" and who is not None:
                self._uid(tag, args, who)
            elif verb in ("NOOP", "CHECK", "CLOSE", "EXPUNGE"):
                self.say(f"{tag} OK {verb} completed")
            elif verb == "LOGOUT":
                self.say("* BYE logging out")
                self.say(f"{tag} OK LOGOUT completed")
                return
            else:
                self.say(f"{tag} BAD unsupported")

    def _uid(self, tag: str, args: str, who: str) -> None:
        sub, _, rest = args.partition(" ")
        sub = sub.upper()
        mine = inbox(who)
        if sub == "SEARCH":
            if "UNSEEN" in rest.upper():
                found = [str(m["id"]) for m in mine if who not in m["seen"]]
            elif rest.upper().startswith("UID "):  # "UID n:*": the last one too (RFC 9051)
                start = int(rest.split()[1].split(":")[0])
                found = [str(m["id"]) for m in mine if m["id"] >= start]
                found = found or ([str(mine[-1]["id"])] if mine else [])
            else:  # ALL, or SINCE a date: every lab message is recent
                found = [str(m["id"]) for m in mine]
            self.say("* SEARCH" + ("" if not found else " " + " ".join(found)))
            self.say(f"{tag} OK SEARCH completed")
        elif sub == "FETCH":
            uid = int(rest.split()[0])
            head = "HEADER.FIELDS" in rest.upper()  # ADR #549: the headers alone, first
            for seq, m in enumerate(mine, 1):
                if m["id"] == uid:
                    raw = base64.b64decode(m["raw"])
                    raw = (
                        raw.replace(b"\r\n", b"\n").split(b"\n\n", 1)[0] + b"\n\n" if head else raw
                    )
                    part = (
                        "BODY[HEADER.FIELDS (SUBJECT IN-REPLY-TO REFERENCES)]"
                        if head
                        else "BODY[]<0>"
                    )
                    self.say(
                        f"* {seq} FETCH (UID {uid} {part} {{{len(raw)}}}".encode()
                        + b"\r\n"
                        + raw
                        + b")\r\n"
                    )
            self.say(f"{tag} OK FETCH completed")
        elif sub == "STORE":
            uid = int(rest.split()[0])
            _mark_seen(uid, who)
            seq = next((i for i, m in enumerate(mine, 1) if m["id"] == uid), 1)
            self.say(f"* {seq} FETCH (UID {uid} FLAGS (\\Seen))")
            self.say(f"{tag} OK STORE completed")
        else:
            self.say(f"{tag} BAD unsupported UID command")


# -- the CLI ----------------------------------------------------------------------------------------


def _lab_tls() -> ssl.SSLContext:
    """The lab CA and the server's certificate (127.0.0.1, mail.cabohoc.example), made once."""
    import datetime
    import ipaddress

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    folder = STATE / "tls"
    cert, key = folder / "server.pem", folder / "server.key"
    if not cert.exists():
        folder.mkdir(parents=True, exist_ok=True)
        now = datetime.datetime.now(datetime.UTC)
        ca_key = ec.generate_private_key(ec.SECP256R1())
        ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "CaboHOC lab CA")])
        ca = (
            x509.CertificateBuilder()
            .subject_name(ca_name)
            .issuer_name(ca_name)
            .public_key(ca_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now)
            .not_valid_after(now + datetime.timedelta(days=365))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False
            )
            .add_extension(
                x509.KeyUsage(False, False, False, False, False, True, True, False, False),
                critical=True,
            )
            .sign(ca_key, hashes.SHA256())
        )
        srv_key = ec.generate_private_key(ec.SECP256R1())
        alt = x509.SubjectAlternativeName(
            [
                x509.DNSName("mail.cabohoc.example"),
                x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
            ]
        )
        srv = (
            x509.CertificateBuilder()
            .subject_name(
                x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "mail.cabohoc.example")])
            )
            .issuer_name(ca_name)
            .public_key(srv_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now)
            .not_valid_after(now + datetime.timedelta(days=365))
            .add_extension(alt, critical=False)
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
                critical=False,
            )
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(srv_key.public_key()), critical=False
            )
            .add_extension(
                x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
            )
            .sign(ca_key, hashes.SHA256())
        )
        pem = serialization.Encoding.PEM
        (folder / "ca.pem").write_bytes(ca.public_bytes(pem))
        cert.write_bytes(srv.public_bytes(pem) + ca.public_bytes(pem))
        key.write_bytes(
            srv_key.private_bytes(
                pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            )
        )
        key.chmod(0o600)
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.load_cert_chain(cert, key)
    return context


class _TlsServer(socketserver.ThreadingTCPServer):
    """Implicit TLS: every connection is wrapped before the protocol starts."""

    context: ssl.SSLContext

    def get_request(self) -> tuple[Any, Any]:
        sock, address = super().get_request()
        return self.context.wrap_socket(sock, server_side=True), address


def serve(user: str, password: str) -> None:
    for handler in (_Smtp, _Imap):
        handler.user, handler.password = user, password
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    _TlsServer.context = _lab_tls()
    servers = [
        socketserver.ThreadingTCPServer(("127.0.0.1", 2525), _Smtp),
        socketserver.ThreadingTCPServer(("127.0.0.1", 1143), _Imap),
        _TlsServer(("127.0.0.1", 2465), _Smtp),
        _TlsServer(("127.0.0.1", 1993), _Imap),
    ]
    for server in servers:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    sys.stdout.write(
        f"lab mail: SMTP 127.0.0.1:2525 (TLS 2465), IMAP 127.0.0.1:1143 (TLS 1993), "
        f"mailbox {user}; CA {STATE / 'tls' / 'ca.pem'}\n"
    )
    sys.stdout.flush()
    threading.Event().wait()


def _body(raw: bytes) -> str:
    parsed = email.message_from_bytes(raw, policy=email.policy.default)
    part = parsed.get_body(preferencelist=("plain", "html"))
    return part.get_content() if part is not None else ""


def reply(number: int, sender: str, body: str, *, to: str | None = None) -> dict[str, Any]:
    """Answer message ``number`` as ``sender``, threaded under it, into the sender's inbox."""
    original = next(m for m in _messages() if m["id"] == number)
    parsed = email.message_from_bytes(
        base64.b64decode(original["raw"]), policy=email.policy.default
    )
    message = EmailMessage()
    message["From"] = sender
    message["To"] = to or str(parsed["From"])
    subject = str(parsed.get("Subject", ""))
    message["Subject"] = subject if subject.lower().startswith("re:") else f"Re: {subject}"
    message["Date"] = email.utils.formatdate(localtime=False)
    message["Message-ID"] = email.utils.make_msgid(domain=sender.split("@")[-1].strip(">"))
    if parsed.get("Message-ID"):
        message["In-Reply-To"] = str(parsed["Message-ID"])
        message["References"] = " ".join(
            filter(None, [str(parsed.get("References", "")), str(parsed["Message-ID"])])
        )
    message.set_content(body)
    recipient = email.utils.parseaddr(str(message["To"]))[1]
    return store(message.as_bytes(), email.utils.parseaddr(sender)[1], [recipient], inbound=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    sub = parser.add_subparsers(dest="action", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--user", default="noc@cabohoc.example")
    s.add_argument("--password", default=os.environ.get("CBH_MAIL_PASSWORD", ""))
    listing = sub.add_parser("list")
    listing.add_argument("--to")
    show = sub.add_parser("show")
    show.add_argument("id", type=int)
    r = sub.add_parser("reply")
    r.add_argument("id", type=int)
    r.add_argument("--sender", required=True)
    r.add_argument("--body-file", type=Path, required=True)
    r.add_argument("--to")
    args = parser.parse_args()
    if args.action == "serve":
        serve(args.user, args.password)
        return 0
    if args.action == "list":
        for m in _messages():
            if args.to and args.to.lower() not in [t.lower() for t in m["to"]]:
                continue
            when = time.strftime("%H:%M:%S", time.gmtime(m["at"]))
            sys.stdout.write(
                f"#{m['id']:<3} {when} {'in ' if m['inbound'] else 'out'} {m['from']} -> {', '.join(m['to'])}: {m['subject']}\n"
            )
        return 0
    if args.action == "show":
        m = next(x for x in _messages() if x["id"] == args.id)
        raw = base64.b64decode(m["raw"])
        sys.stdout.write(
            f"From: {m['from']}\nTo: {', '.join(m['to'])}\nSubject: {m['subject']}\n\n{_body(raw)}\n"
        )
        return 0
    entry = reply(args.id, args.sender, args.body_file.read_text(encoding="utf-8"), to=args.to)
    sys.stdout.write(f"delivered #{entry['id']} to {', '.join(entry['to'])}: {entry['subject']}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

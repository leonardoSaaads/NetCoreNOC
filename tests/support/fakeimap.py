"""An IMAP mailbox in memory, answering the `imaplib` calls `crosscutting/mailing/inbox.py` makes
(#549).

Not a network server: it stands where `inbox._open` would return an `imaplib.IMAP4`, so what is
checked is the conversation the appliance holds — which SEARCH it sends, what it FETCHes, that it
opens INBOX read-only and never STOREs a flag. The real protocol is exercised against GreenMail in
the lab (`tests/lab/README.md`).
"""

from __future__ import annotations

from typing import Any


class FakeImap:
    """INBOX as ``{uid: message bytes}``, with its UIDVALIDITY."""

    def __init__(self, messages: dict[int, bytes] | None = None, validity: int = 9) -> None:
        self.messages: dict[int, bytes] = dict(messages or {})
        self.validity = validity
        self.calls: list[tuple[Any, ...]] = []
        self.readonly: bool | None = None
        #: UIDs whose FETCH the server refuses (``NO``).
        self.refuse: set[int] = set()

    def login(self, user: str, _password: str) -> tuple[str, list[bytes]]:
        self.calls.append(("LOGIN", user))
        return "OK", [b"logged in"]

    def select(self, mailbox: str, readonly: bool = False) -> tuple[str, list[bytes]]:
        self.calls.append(("SELECT", mailbox))
        self.readonly = readonly
        return "OK", [str(len(self.messages)).encode()]

    def response(self, code: str) -> tuple[str, list[bytes | None]]:
        return code, [str(self.validity).encode()] if code == "UIDVALIDITY" else [None]

    def uid(self, command: str, *args: str) -> tuple[str, list[Any]]:
        self.calls.append((command, *args))
        if command == "SEARCH":
            if args[0] == "SINCE":
                found = sorted(self.messages)
            else:  # "UID n:*" — the last message too when every UID is below n (RFC 9051)
                start = int(args[0].split()[1].split(":")[0])
                found = [u for u in sorted(self.messages) if u >= start]
                found = found or ([max(self.messages)] if self.messages else [])
            return "OK", [" ".join(str(u) for u in found).encode()]
        if command == "FETCH":
            uid = int(args[0])
            if uid in self.refuse:
                return "NO", [None]
            raw = self.messages.get(uid)
            if raw is None:
                return "OK", [None]
            if "HEADER.FIELDS" in args[1]:
                raw = raw.replace(b"\r\n", b"\n").split(b"\n\n", 1)[0] + b"\n\n"
            return "OK", [(f"{uid} (UID {uid} BODY[] {{{len(raw)}}}".encode(), raw), b")"]
        raise AssertionError(f"the appliance must not send {command}: the mailbox is read-only")

    def fetched_whole(self) -> list[int]:
        return [int(c[1]) for c in self.calls if c[0] == "FETCH" and "HEADER" not in c[2]]

    def logout(self) -> None:
        self.calls.append(("LOGOUT",))

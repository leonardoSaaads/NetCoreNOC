"""A syslog datagram as one line: who, how serious, which program, what it says (ADR #606).

RFC 5424 has fields; RFC 3164 only describes what devices were already sending, and vendors agree on
little beyond ``<PRI>``. So what is read is what can be read with certainty, and the rest stays in
the text: the priority, RFC 5424's header or RFC 3164's time and host, and the program — or, where
a network device writes ``%FACILITY-SEVERITY-MNEMONIC:``, that. The arrival is the line's time: a
device's clock is a claim, and a trap is stamped the same way.

Each reading looks once from the left and is bounded; nothing here can be made slow by a line.
"""

from __future__ import annotations

import re

from netcorenoc.ingest.wire.events import SyslogLine
from netcorenoc.ingest.wire.sysgate import priority

__all__ = ["MAX_TEXT", "read"]

#: RFC 5424 §6.1: a receiver should take 2 048 octets. What is kept of the text is half of that.
MAX_TEXT = 1024
_MAX_READ = 4096

_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+")
_RFC5424 = re.compile(r"1 (\S{1,64}) (\S{1,255}) (\S{1,48}) (\S{1,128}) (\S{1,32}) ")
_TIME = re.compile(
    r"[*.]?(?:\d{1,10}: )?[*.]?(?:"
    r"[A-Z][a-z]{2} [ \d]\d (?:\d{4} )?\d\d:\d\d:\d\d(?:\.\d{1,6})?(?: [A-Z]{1,5})?"
    r"|\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:?\d\d)?"
    r")[: ]\s?"
)
_HOST = re.compile(r"([A-Za-z0-9][\w.:-]{0,254}) (?=[\w%/.\[])")
_PROGRAM = re.compile(r"([A-Za-z][\w./-]{0,47})(?:\[\d{1,10}\])?: ")
_MNEMONIC = re.compile(r"%{1,2}([A-Za-z0-9_/-]{3,80})")


def _data(text: str) -> str:
    """What follows RFC 5424's structured data: ``-``, or ``[id name="value"]…``."""
    if text.startswith("- "):
        return text[2:]
    if text == "-":
        return ""
    at, quoted = 0, False
    while at < len(text) and text[at] == "[":
        at += 1
        while at < len(text) and (quoted or text[at] != "]"):
            if text[at] == "\\":
                at += 1
            elif text[at] == '"':
                quoted = not quoted
            at += 1
        at += 1
    return text[at:].lstrip()


def read(source: str, datagram: bytes, ts: float) -> SyslogLine:
    """The line ``datagram`` holds. Whatever follows a valid priority is some line: never fails."""
    pri = priority(datagram)
    body = datagram[datagram.find(b">", 1, 5) + 1 if pri is not None else 0 :][:_MAX_READ]
    text = _CONTROL.sub(" ", body.decode("utf-8", "replace").lstrip("\ufeff")).strip()
    host = program = ""
    header = _RFC5424.match(text)
    if header:
        host = "" if header[2] == "-" else header[2]
        program = "" if header[3] == "-" else header[3]
        text = _data(text[header.end() :]).lstrip("\ufeff ")
        if header[5] != "-" and header[5] not in text:  # Junos names the message there alone
            text = f"{header[5]}: {text}"
    else:
        stamp = _TIME.match(text)
        if stamp:
            text = text[stamp.end() :].lstrip()
            named = _HOST.match(text)
            if named and not named[1].startswith("%"):
                host, text = named[1], text[named.end() :]
    mnemonic = _MNEMONIC.search(text, 0, 160)
    if mnemonic:
        program, text = mnemonic[1], text[mnemonic.start() :]
    elif not program:
        said = _PROGRAM.match(text)
        if said:
            program, text = said[1], text[said.end() :]
    value = 13 if pri is None else pri  # RFC 3164 §4.3.3: user, notice
    return SyslogLine(
        device=source,
        ts=ts,
        severity=value & 7,
        facility=value >> 3,
        host=host[:255],
        program=program[:80],
        text=text[:MAX_TEXT],
    )

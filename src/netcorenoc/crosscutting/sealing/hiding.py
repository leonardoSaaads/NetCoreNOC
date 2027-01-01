"""Passwords and keys taken out of what a device says, before anybody or anything reads it (ADR
#603).

A configuration carries the device's passwords, its SNMP communities and its routing keys. None of
them helps to solve a case, and a case is read by the NOC, by an AI provider and sometimes by the
customer. So :func:`hide` writes :data:`HIDDEN` in their place where the text enters: a command's
answer (`executor.py`, `telnet.py`), a file a routine brings, one a person attaches
(`casefiles.py`). What is hidden is never stored, so there is nothing to protect afterwards.

It knows the ways of Cisco, Juniper, Nokia, Huawei, Arista, Ciena and MikroTik, of FreeRADIUS's own
log, of JSON, XML and ``name=value``, and what a hash looks like whatever stands before it. **It is
not a proof**: a vendor may write a secret in a way nobody listed here, so a routine names others
with ``hide``. What is not text cannot be cleaned, and is said to be so where it is shown.

A BGP community is not a secret and stays; so does *Failed password for root*.

Pure, and linear in the text whatever it says: a repeat with no bound may only stand where what is
before it cannot begin inside it, or one line made for it would hold the process for hours.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence

__all__ = ["HIDDEN", "hide"]

HIDDEN = "<hidden>"
#: A key that never ends hides this many lines and no more.
_KEY_LINES = 200

#: How a configuration says what kind of secret comes next: `7`, `encrypted`, `level 5 9`. Never
#: given back (`+`), or a text cleaned twice would lose the `7` before what is already hidden.
_TYPE = (
    r"(?:(?:\d{1,3}|0x|encrypted|unencrypted|cipher|irreversible-cipher|simple|plain(?:-?text)?|"
    r"clear(?:-?text)?|ascii(?:-text)?|hex(?:adecimal)?|hash2?|md5|sha\d{0,3}|level[ ]\d{1,2}|"
    r"type[ ]\d{1,2})[ \t]{1,8}){0,3}+"
)
#: A quoted text whole, or a word.
_VALUE = r"(?P<value>\"(?:[^\"\\]|\\.)*\"|'[^']*'|\S+)"
#: What follows `password` when a sentence is about one.
_PROSE = (
    r"(?!(?:for|from|is|was|has|have|does|did|do|not|of|to|on|and|or|the|by|with|at|in|expire[sd]?|changed?|"
    r"encryption|recovery|strength-check|policy|required|prompt|attempts?|failure|failed|aging|"
    r"history|length|ok|reset|updated?|login|none|null|true|false|add|set|print|remove|disable|enable|\{|\[|\(|<hidden>)"
    r"(?=[\s.,;:\"']|\Z))"
)
_SAYS = r"[\"']?(?:[ \t]{0,8}(?:=>|[:=])[ \t]{0,8}|[ \t]{1,8})"
_IS = r"[\"']?[ \t]{0,8}(?:=>|[:=])[ \t]{0,8}"


def _rule(text: str) -> re.Pattern[str]:
    return re.compile(text, re.IGNORECASE)


_RULES = (
    # What a hash looks like, whatever stands before it: first, as one may hold spaces.
    _rule(r"(?<![\w$])(?P<value>\$(?:1[ac]?|2[abxy]|5|6|7|8|9|14|y|sha1)\$[^\s\"';,]{4,512})"),
    _rule(r"(?P<value>%(?:\^%#|\$%\$|@%@).{1,400}?%(?:\^%#|\$%\$|@%@))"),
    _rule(
        r"(?:password|passwd|passphrase|secret|pre-?shared-key|preshared|\bpsk|key-string|"
        rf"auth(?:entication)?-key|md5-key|session-key){_SAYS}{_TYPE}{_PROSE}{_VALUE}"
    ),
    _rule(
        r"(?:(?:api|access|auth|private|priv|client|session|refresh|shared|encryption|security)"
        rf"[-_ ]?(?:key|token)|\btoken|\bpwd|[_-]pass){_IS}{_TYPE}{_PROSE}{_VALUE}"
    ),
    _rule(rf"(?:tacacs|radius)\S{{0,40}}[ \t][^\n]{{0,200}}?\bkey[ \t]{{1,8}}{_TYPE}{_VALUE}"),
    # What FreeRADIUS logs of a sign-in, `[user/password]`, and the keys it gives a concentrator.
    _rule(
        r"\bLogin[ ](?:OK|incorrect)\b[^\n\[]{0,300}\[[^\s/\]]{1,253}/(?!<)(?P<value>.{1,256}?)"
        r"(?=\][ ]\(from[ ]client)"
    ),
    _rule(r"\bMPPE-(?:send|recv)-key[ \t=:]{1,8}(?P<value>\"[^\"]*\"|[^\s>]+)"),
    _rule(rf"\A[ \t]*key[ \t]{{1,8}}(?:\d|hexadecimal|ascii-text)[ \t]{{1,8}}{_VALUE}"),
    _rule(rf"message-digest-key[ \t]{{1,8}}\d{{1,3}}[ \t]{{1,8}}\w+[ \t]{{1,8}}{_TYPE}{_VALUE}"),
    _rule(rf"isakmp[ \t]{{1,8}}key[ \t]{{1,8}}{_TYPE}{_VALUE}"),
    _rule(rf"\bauthentication[ \t]{{1,8}}text[ \t]{{1,8}}{_TYPE}{_VALUE}"),
    _rule(rf"\bcipher[ \t]{{1,8}}(?!suite|tls|ssl|ecdhe|dhe|rsa|aes|chacha|<hidden>){_VALUE}"),
    # SNMP: who may read, who is told, and the two keys of a v3 user.
    _rule(
        r"snmp[\w-]{0,40}[ \t]{1,8}community[ \t]{1,8}(?:(?:read|write|ro|rw)[ \t]{1,8}){0,2}"
        rf"(?!(?:name|string)\b){_TYPE}{_VALUE}"
    ),
    _rule(
        r"snmp-server[ \t]{1,8}host[ \t]{1,8}\S+[ \t]{1,8}(?:(?:traps?|informs?|version|1|2c|3|"
        rf"noauth|auth|priv)[ \t]{{1,8}}){{0,6}}{_VALUE}"
    ),
    _rule(rf"\A[ \t]*community[ \t]{{1,8}}{_VALUE}(?=[ \t]+(?:\{{|(?:hash2?[ \t]+)?rw?a?\b))"),
    _rule(rf"\bcommunity[ \t]{{1,8}}(?:name|string)[ \t]{{0,8}}[:=]?[ \t]{{0,8}}{_VALUE}"),
    _rule(rf"\bauth[ \t]{{1,8}}(?:md5|sha\S*|hmac\S*)[ \t]{{1,8}}{_TYPE}{_VALUE}"),
    _rule(rf"\bpriv[ \t]{{1,8}}(?:3?des\S*|aes\S*)[ \t]{{1,8}}{_TYPE}{_VALUE}"),
    # In an address, a header, a tag.
    _rule(r"://[^\s/:@]{1,100}:(?P<value>[^\s/@]{1,200})@"),
    _rule(
        rf"\bauthorization{_IS}[\"']?(?:(?:bearer|basic|digest|token)[ \t]{{1,8}})?+(?!<hidden>)"
        rf"{_VALUE}"
    ),
    _rule(r"\bbearer[ \t]{1,8}(?P<value>[a-z0-9._~+/=-]{16,})"),
    _rule(r"<[\w:-]{0,40}(?:password|passphrase|secret)[\w-]{0,20}>(?P<value>[^<]{1,2000})</"),
)
#: A line with none of these has none of the above: most lines are asked this and nothing more.
_MAY = _rule(
    r"pass|secret|key|token|psk|pre-?shared|community|cipher|snmp|tacacs|radius|auth|priv|pwd|"
    r"bearer|login|\$\w{1,4}\$|%[\^$@]%|://"
)
#: A document on one line is read in pieces of about this size, each ending before a JSON name or
#: between two tags: one search over all of it would hold up everything else this process does.
_PIECE, _NAME = 64 * 1024, re.compile(r",[ \t]?\"|(?<=>)<")
_BEGIN, _END = re.compile(r"-----BEGIN [A-Z0-9 ]{0,40}PRIVATE KEY"), "-----END "


def _once(found: re.Match[str]) -> str:
    """The match with its value hidden; the quotes and the `;` or `,` around it stay."""
    value, start = found["value"], found.start("value") - found.start()
    if value in {HIDDEN, '""', "''"}:
        return found.group(0)
    head, tail = "", ""
    if len(value) > 1 and value[0] in "\"'" and value[-1] == value[0]:
        head = tail = value[0]
    else:
        tail = value[len(value.rstrip(";,)}]\r")) :]
    whole = found.group(0)
    return f"{whole[:start]}{head}{HIDDEN}{tail}{whole[start + len(value) :]}"


def _keys(line: str) -> tuple[str, int, bool]:
    """A line without the private keys that begin in it: how many, and whether one goes on."""
    out: list[str] = []
    count = at = 0
    while (begins := _BEGIN.search(line, at)) is not None:
        count += 1
        out += [line[at : begins.start()], HIDDEN]
        ends = line.find(_END, begins.end())
        if ends < 0:
            return "".join(out), count, True
        rest = line.find("-----", ends + len(_END))
        at = rest + 5 if rest >= 0 else len(line)
    return "".join([*out, line[at:]]), count, False


def _pieces(line: str) -> Iterator[str]:
    start = 0
    while len(line) - start > _PIECE and (cut := _NAME.search(line, start + _PIECE)) is not None:
        yield line[start : cut.start()]
        start = cut.start()
    yield line[start:] if start else line


def hide(text: str, after: Sequence[str] = ()) -> tuple[str, int]:
    """``text`` without its secrets, and how many there were. ``after``: phrases of the customer's
    own; what stands behind one, to the end of its line, goes too."""
    own = [
        _rule(rf"{re.escape(phrase.strip())}[ \t:=]*(?P<value>[^\r]+)")
        for phrase in after
        if phrase.strip()
    ]
    out: list[str] = []
    count = skipping = 0
    for line in text.split("\n"):
        if skipping:
            skipping = 0 if _END in line else skipping - 1
            continue
        if "PRIVATE KEY" in line:
            line, keys, on = _keys(line)
            count += keys
            skipping = _KEY_LINES if on else 0
        done = []
        for piece in _pieces(line):
            before = piece.count(HIDDEN)
            for rule in (*own, *_RULES) if _MAY.search(piece) else own:
                piece = rule.sub(_once, piece)
            count += piece.count(HIDDEN) - before
            done.append(piece)
        out.append("".join(done))
    return "\n".join(out), count

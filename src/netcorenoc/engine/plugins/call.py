"""One request of a plugin: made as its document says, and its answer read (ADR #580).

Each value is written for the place it goes to: percent-encoded in an address, one JSON value in
JSON, one line in a header. So a case titled ``","chat_id":"1`` is a title, wherever it lands.

A key that ends in ``?`` is left out when a value it names is empty: ``"thread_ts?":
"{kept.message}"`` is a reply once there is a message to answer, and a message before.

A refusal is one of two things (:class:`CallError`): the plugin's to wait for (no answer, a limit, a
token revoked, or a reason its document lists under ``retry``), or this one request's, which will
never be taken. The reason is the other side's own words, with every secret in it struck out: some
systems repeat the token they refuse.

Blocking, as the client it uses is: callers run it in a thread.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import re
import secrets as entropy
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

from netcorenoc.crosscutting.net import outbound
from netcorenoc.engine.noc import casefiles
from netcorenoc.engine.noc.casefiles import CaseFile
from netcorenoc.engine.plugins import settings, template
from netcorenoc.engine.plugins.model import Reading, Request

__all__ = [
    "CallError",
    "Taken",
    "dig",
    "encoded",
    "filled",
    "headers",
    "meets",
    "redact",
    "send",
    "target",
]

_LATER = frozenset({401, 403, 408, 425, 429})
_PREFIX = "whsec_"
#: What stands in the query of an address, already encoded.
_ASKED = "=&%+,:;@/?!$'()*-._~[]"
#: One step of a path: a name, a place in a list, or ``[to.name=Done]``, the one of a list that is.
_STEP = re.compile(r"([^.\[\]]*)(?:\[([^=\[\]]+)=([^\[\]]*)\])?(?:\.|\Z)")


class CallError(Exception):
    """A request that was not taken, in a sentence for the person who set the plugin up.

    ``again``: the plugin is at fault, so it and what waits behind it tries later, ``after`` seconds
    when the other side said how long. ``moved``: settings the other side says have changed.
    ``status`` is what it answered with; 0 when it did not.
    """

    def __init__(
        self,
        text: str,
        *,
        again: bool = True,
        after: float | None = None,
        moved: Mapping[str, str] | None = None,
        status: int = 0,
    ) -> None:
        super().__init__(text)
        self.again, self.after, self.moved = again, after, dict(moved or {})
        self.status = status


@dataclass(frozen=True)
class Taken:
    """What came back: its data, its text, and whether the reason it gave was one to ignore."""

    data: Any = None
    text: str = ""
    ignored: bool = False
    #: What it answered with that is a file, for the case (ADRs #595, #604).
    files: tuple[CaseFile, ...] = ()


@lru_cache(maxsize=1024)
def _steps(path: str) -> tuple[tuple[str, str, str], ...]:
    """A path as its steps; none when it is not one, as a value put in it can make it."""
    steps, at = [], 0
    while at < len(path):
        step = _STEP.match(path, at)
        if step is None or step.end() == at:
            return ()
        steps.append((step.group(1), step.group(2) or "", step.group(3) or ""))
        at = step.end()
    return tuple(steps)


def _into(data: Any, step: str) -> Any:
    if isinstance(data, Mapping):
        return data.get(step)
    if isinstance(data, list) and step.isdigit() and int(step) < len(data):
        return data[int(step)]
    return None


def _follow(data: Any, path: str) -> Any:
    steps = _steps(path)
    for name, where, wanted in steps:
        if name:
            data = _into(data, name)
        if where:
            listed = data if isinstance(data, list) and wanted else ()  # nothing asked is nobody
            data = next((i for i in listed if template.written(_follow(i, where)) == wanted), None)
    return data if steps else None


def dig(data: Any, paths: Iterable[str]) -> Any:
    """What stands at the first of ``paths`` that is there; None when none is."""
    return next((found for path in paths if (found := _follow(data, path)) is not None), None)


def meets(data: Any, wanted: Mapping[str, Any], values: template.Values) -> bool:
    """Whether what stands at each path of ``wanted`` is what it says, as in a condition."""
    found = {path: dig(data, (path,)) for path in wanted}
    return template.holds(wanted, {**values, **found})


def redact(text: str, secrets: Iterable[str]) -> str:
    """``text`` without any of ``secrets``, as they are or as an address carries them. Of a secret
    that is an address, what stands behind its host goes too: a receiver may echo it alone."""
    whole = list(secrets)
    behind = [s.partition("://")[2].partition("/")[2] for s in whole if "://" in s]
    for secret in sorted((s for s in whole + behind if len(s) >= 6), key=len, reverse=True):
        for form in (secret, quote(secret, safe=""), quote(secret, safe=":@")):
            text = text.replace(form, "•••")
    return text


def _lacks(shape: Any, values: template.Values) -> bool:
    if isinstance(shape, Mapping):
        return any(_lacks(v, values) for k, v in shape.items() if not str(k).endswith("?"))
    if isinstance(shape, list):
        return any(_lacks(v, values) for v in shape)
    return isinstance(shape, str) and template.lacks(shape, values)


def _kept(shape: Mapping[str, Any], values: template.Values) -> dict[str, Any]:
    """The keys that stay, by name: one ending in ``?`` goes when a value it names is empty."""
    return {
        key.removesuffix("?"): inside
        for key, inside in shape.items()
        if not key.endswith("?") or not _lacks(inside, values)
    }


def filled(shape: Any, values: template.Values) -> Any:
    """A JSON body with its values in place."""
    if isinstance(shape, Mapping):
        return {k: filled(inside, values) for k, inside in _kept(shape, values).items()}
    if isinstance(shape, list):
        return [filled(inside, values) for inside in shape]
    return template.typed(shape, values) if isinstance(shape, str) else shape


def _in_address(text: str, through: Sequence[str]) -> str:
    """A value inside an address: one step of it, or several where it is filtered as a path. It
    never climbs: a step that is only dots is left out."""
    if text in (".", ".."):
        return ""
    return quote(text, safe="/:@" if "path" in through else ":@")


def address(url: str, values: template.Values) -> str:
    """The URL with its values in place. The host is written out or an address field's own
    (`actiondoc.address`); everything behind it is encoded."""
    whole = re.match(r"\{([a-z0-9_]+)\}", url)
    if whole is not None:
        base = template.written(values.get(whole.group(1)))
        rest = url[whole.end() :]
        base = base.rstrip("/") if rest.startswith("/") else base
        return base + template.fill(rest, values, _in_address)
    scheme, _, rest = url.partition("://")
    host, slash, path = rest.partition("/")
    reached = template.fill(host, values)
    return f"{scheme}://{reached}{slash}{template.fill(path, values, _in_address)}"


def target(request: Request, values: template.Values) -> str:
    """The whole address of a request, what it asks with (``query``) included."""
    url = address(request.url, values)
    asked = {k: template.fill(text, values) for k, text in _kept(request.query, values).items()}
    if not asked:
        return url
    return f"{url}{'&' if '?' in url else '?'}{urlencode(asked, quote_via=quote, safe='')}"


def headers(
    given: Mapping[str, str], basic: tuple[str, str] | None, values: template.Values
) -> dict[str, str]:
    """The headers, each one line whatever its value holds. A login goes when a value it names is
    empty, as a header ending in ``?`` does."""
    out = {
        name: " ".join(template.fill(text, values).split()).encode().decode("latin-1")
        for name, text in _kept(given, values).items()
    }
    signed = "Authorization" in out  # a token wins over a login left from before
    if basic is not None and not signed and not any(template.lacks(b, values) for b in basic):
        pair = ":".join(template.fill(part, values) for part in basic)
        out["Authorization"] = "Basic " + base64.b64encode(pair.encode()).decode()
    return out


def sign(secret: str, message: str, at: int, body: bytes) -> str:
    """The signature Standard Webhooks (https://www.standardwebhooks.com) asks for."""
    try:
        key = base64.b64decode(secret.removeprefix(_PREFIX), validate=True)
    except binascii.Error:
        key = b""
    if not secret.startswith(_PREFIX) or not 24 <= len(key) <= 64:
        raise CallError("the signing secret is whsec_ and 24 to 64 bytes in base64")
    mac = hmac.new(key, f"{message}.{at}.".encode() + body, hashlib.sha256)
    return "v1," + base64.b64encode(mac.digest()).decode("ascii")


def _parts(form: Mapping[str, str], files: Mapping[str, Any]) -> tuple[bytes, str]:
    """A form with files in it (``multipart/form-data``)."""
    mark = "netcorenoc" + entropy.token_hex(16)
    out = [
        f'--{mark}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in form.items()
    ]
    for name, stored in files.items():
        if isinstance(stored, template.Sent):  # its name is letters, digits and `. _ -`
            kind, raw, called = "application/octet-stream", stored.data, str(stored)
        else:
            kind, raw = settings.image(stored)
            called = f"{name}.{kind.partition('/')[2]}"
        out.append(
            f'--{mark}\r\nContent-Disposition: form-data; name="{name}"; '
            f'filename="{called}"\r\nContent-Type: {kind}\r\n\r\n'.encode()
            + raw
            + b"\r\n"
        )
    return b"".join(out) + f"--{mark}--\r\n".encode(), f"multipart/form-data; boundary={mark}"


def encoded(request: Request, values: template.Values) -> tuple[bytes | None, str]:
    """The body and its content type."""
    if request.form is not None or request.files:
        given = _kept(request.form or {}, values)
        form = {key: template.fill(text, values) for key, text in given.items()}
        files = {n: values.get(f) or "" for n, f in request.files.items()}
        if any(files.values()):
            return _parts(form, {n: v for n, v in files.items() if v})
        return urlencode(form).encode(), "application/x-www-form-urlencoded"
    if request.json is not None:
        body = json.dumps(filled(request.json, values), ensure_ascii=False, separators=(",", ":"))
        return body.encode(), "application/json; charset=utf-8"
    if request.file:
        whole = values.get(request.file)
        return whole.data if isinstance(whole, template.Sent) else b"", "application/octet-stream"
    if request.text is not None:
        return template.fill(request.text, values).encode(), "text/plain; charset=utf-8"
    return None, ""


def _read(answer: outbound.Answer) -> tuple[Any, str]:
    text = answer.body.decode("utf-8", "replace")
    try:
        return json.loads(text), text
    except ValueError, RecursionError:
        return None, text


def _seconds(value: Any) -> float | None:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def judge(status: int, data: Any, reading: Reading, secrets: Iterable[str], host: str) -> bool:
    """Whether the answer is a yes: True, False when its reason is one to ignore, and
    :class:`CallError` for a no."""
    fine = 200 <= status < 300 and all(
        dig(data, (path,)) == wanted for path, wanted in reading.ok.items()
    )
    if fine:
        return True
    said = dig(data, reading.error)
    reason = redact(" ".join(str(said).split()) if said else f"HTTP {status}", secrets)[:200]
    known = reason.lower()
    if any(phrase in known for phrase in reading.ignore):
        return False
    moved = {
        name: template.written(to)
        for name, paths in reading.moved.items()
        if (to := dig(data, paths)) is not None
    }
    again = (
        bool(moved) or status in _LATER or status >= 500 or any(p in known for p in reading.retry)
    )
    raise CallError(
        f"{host} refused: {reason}",
        again=again,
        after=_seconds(dig(data, reading.wait)),
        moved=moved,
        status=status,
    )


def send(
    request: Request,
    reading: Reading,
    values: template.Values,
    secrets: Iterable[str],
    *,
    inside: bool,
    message: str = "",
    brings: str = "",
    asked: str = "",
) -> Taken:
    """Make ``request`` and read its answer. ``inside``: somebody who may allowed it to reach this
    network's own addresses. ``message`` is what a signed request is known by, on every attempt.
    ``brings``: the answer is a file, and this is its name. ``asked``: what a list's next page is
    asked with, as the other side wrote it; where it is asked for stays the document's."""
    secrets = list(secrets)
    url = target(request, values)
    if asked:
        url = f"{url.partition('?')[0]}?{quote(asked, safe=_ASKED)}"
    body, kind = encoded(request, values)
    said = headers(request.headers, request.basic, values)
    if kind:
        said.setdefault("Content-Type", kind)
    if request.sign:
        now = int(time.time())
        name = re.sub(r"[^A-Za-z0-9_-]", "_", message) or f"msg_{entropy.token_hex(12)}"
        said |= {
            "webhook-id": name,
            "webhook-timestamp": str(now),
            "webhook-signature": sign(template.fill(request.sign, values), name, now, body or b""),
        }
    try:
        answer = outbound.request(
            request.method,
            url,
            body=body,
            headers=said,
            public_only=not inside,
            longer=casefiles.allowed if not brings else lambda _first: casefiles.MAX_BYTES,
        )
    except outbound.OutboundError as exc:
        raise CallError(redact(str(exc), secrets)) from None
    files: tuple[CaseFile, ...] = ()
    if answer.ok and (brings or casefiles.looks(answer.body)):
        try:
            files = (casefiles.of(brings or urlsplit(url).path, answer.body),)
        except casefiles.FileError as exc:
            raise CallError(str(exc), again=False) from None
    data, text = _read(answer) if not files else (dict(files[0].values), files[0].text)
    host = urlsplit(url).hostname or "it"
    try:
        yes = judge(answer.status, data, reading, secrets, host)
    except CallError as refused:
        if refused.after is None:
            refused.after = answer.retry_after
        raise
    return Taken(data, redact(text, secrets), ignored=not yes, files=files)

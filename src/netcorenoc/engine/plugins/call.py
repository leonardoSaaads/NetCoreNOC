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
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

from netcorenoc.crosscutting.net import outbound
from netcorenoc.engine.plugins import settings, template
from netcorenoc.engine.plugins.model import Reading, Request

__all__ = ["CallError", "Taken", "dig", "encoded", "filled", "headers", "redact", "send"]

_LATER = frozenset({401, 403, 408, 425, 429})
_PREFIX = "whsec_"


class CallError(Exception):
    """A request that was not taken, in a sentence for the person who set the plugin up.

    ``again``: the plugin is at fault, so it and what waits behind it tries later, ``after`` seconds
    when the other side said how long. ``moved``: settings the other side says have changed.
    """

    def __init__(
        self,
        text: str,
        *,
        again: bool = True,
        after: float | None = None,
        moved: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(text)
        self.again, self.after, self.moved = again, after, dict(moved or {})


@dataclass(frozen=True)
class Taken:
    """What came back: its data, its text, and whether the reason it gave was one to ignore."""

    data: Any = None
    text: str = ""
    ignored: bool = False


def dig(data: Any, paths: Iterable[str]) -> Any:
    """What stands at the first of ``paths`` that is there; None when none is."""
    for path in paths:
        found = data
        for step in path.split("."):
            if isinstance(found, Mapping):
                found = found.get(step)
            elif isinstance(found, list) and step.isdigit() and int(step) < len(found):
                found = found[int(step)]
            else:
                found = None
                break
        if found is not None:
            return found
    return None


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
    (`parts.address`); everything behind it is encoded."""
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


def headers(
    given: Mapping[str, str], basic: tuple[str, str] | None, values: template.Values
) -> dict[str, str]:
    """The headers, each one line whatever its value holds. A login goes when a value it names is
    empty, as a header ending in ``?`` does."""
    out = {
        name: " ".join(template.fill(text, values).split()).encode().decode("latin-1")
        for name, text in _kept(given, values).items()
    }
    if basic is not None and not any(template.lacks(part, values) for part in basic):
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


def _parts(form: Mapping[str, str], files: Mapping[str, str]) -> tuple[bytes, str]:
    """A form with files in it (``multipart/form-data``)."""
    mark = "netcorenoc" + entropy.token_hex(16)
    out = [
        f'--{mark}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in form.items()
    ]
    for name, stored in files.items():
        kind, raw = settings.image(stored)
        ending = kind.partition("/")[2]
        out.append(
            f'--{mark}\r\nContent-Disposition: form-data; name="{name}"; '
            f'filename="{name}.{ending}"\r\nContent-Type: {kind}\r\n\r\n'.encode()
            + raw
            + b"\r\n"
        )
    return b"".join(out) + f"--{mark}--\r\n".encode(), f"multipart/form-data; boundary={mark}"


def encoded(request: Request, values: template.Values) -> tuple[bytes | None, str]:
    """The body and its content type."""
    if request.form is not None or request.files:
        given = _kept(request.form or {}, values)
        form = {key: template.fill(text, values) for key, text in given.items()}
        files = {n: str(values.get(f) or "") for n, f in request.files.items()}
        if any(files.values()):
            return _parts(form, {n: v for n, v in files.items() if v})
        return urlencode(form).encode(), "application/x-www-form-urlencoded"
    if request.json is not None:
        body = json.dumps(filled(request.json, values), ensure_ascii=False, separators=(",", ":"))
        return body.encode(), "application/json; charset=utf-8"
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
    )


def send(
    request: Request,
    reading: Reading,
    values: template.Values,
    secrets: Iterable[str],
    *,
    inside: bool,
    message: str = "",
) -> Taken:
    """Make ``request`` and read its answer. ``inside``: somebody who may allowed it to reach this
    network's own addresses. ``message`` is what a signed request is known by, on every attempt."""
    secrets = list(secrets)
    url = address(request.url, values)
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
            request.method, url, body=body, headers=said, public_only=not inside
        )
    except outbound.OutboundError as exc:
        raise CallError(redact(str(exc), secrets)) from None
    data, text = _read(answer)
    host = urlsplit(url).hostname or "it"
    try:
        yes = judge(answer.status, data, reading, secrets, host)
    except CallError as refused:
        if refused.after is None:
            refused.after = answer.retry_after
        raise
    return Taken(data, redact(text, secrets), ignored=not yes)

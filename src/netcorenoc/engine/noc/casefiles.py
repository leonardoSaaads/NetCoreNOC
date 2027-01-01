"""A file in a case: whatever a routine brings, a plugin answers with or a person attaches (ADRs
#595, #602, #603).

A NOC engineer opens the VPN, then the equipment, and copies out what the case needs: the OTDR
trace, the log, the configuration, a capture. A routine does it, and **no kind of file needs code
here**: :func:`of` takes any, in four steps.

1. **What it is** comes from its bytes: a trace this appliance reads (`otdr.py`), a picture, text,
   or bytes to download. `filetypes.py` gives it a name.
2. **Its secrets go**, when it is text (`hiding.py`), before anything is kept. A file that is not
   text cannot be cleaned: it is marked ``sealed``, and no agent reads it.
3. **What to look for** is the customer's (:class:`Keep`): the phrases a routine marks are counted
   and shown first.
4. **What it says** is a line of the feed (:attr:`CaseFile.text`) and values a routine tests
   (:attr:`CaseFile.values`).

Two formats are read here, because their numbers decide what a routine does next: an OTDR trace,
which says how far the fibre goes and where it loses, and what a broadband concentrator and its
RADIUS server write (`radiusview.py`): how many subscribers fell, where and why. That one stays a
text, read line by line like any other; what it says is added to it.

Pure.
"""

from __future__ import annotations

import hashlib
import json
import re
import struct
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from netcorenoc.crosscutting.sealing import hiding
from netcorenoc.engine.noc import filetypes, otdr, radiusview
from netcorenoc.engine.noc.readings import spelled

__all__ = [
    "FIELDS",
    "MAX_BYTES",
    "MAX_IN_CASE",
    "MAX_TOTAL",
    "PLAIN",
    "CaseFile",
    "FileError",
    "Keep",
    "allowed",
    "clean_name",
    "clean_path",
    "drawn",
    "looks",
    "of",
    "readable",
    "size_of",
]

#: The largest file, and the most files and bytes one case keeps.
MAX_BYTES = 12 * 1024 * 1024
MAX_IN_CASE = 60
MAX_TOTAL = 96 * 1024 * 1024
#: The largest trace or picture a plugin answers with when nobody asked it for a file.
MAX_DRAWN = 4 * 1024 * 1024
#: What a trace or a picture tells a routine, as ``step.field``, and what any file does.
PLAIN = frozenset({"kind", "name", "size", "lines", "marked", "hidden", "file"})
FIELDS = (
    PLAIN
    | {"end_km", "loss_db", "orl_db", "events", "worst_km", "worst_loss_db", "wavelength_nm"}
    | radiusview.FIELDS
)
#: The events of a trace, and the marked lines of a text, said in words; the screen has them all.
_TOLD, _SHOWN = 40, 12
_LINE = 240
_PATH = re.compile(r"[A-Za-z0-9._:/+ @=,~-]{1,250}")
#: Where a system keeps what opens it: no case needs one of these.
_KEPT_APART = re.compile(
    r"(?:\A|/)(?:g?shadow-?|(?:master\.)?passwd|sudoers|\.ssh|\.gnupg|\.netrc|\.pgpass|id_(?:rsa|dsa|ecdsa|ed25519)[\w.-]*|"
    r"ssh_host_[\w.-]+)(?:/|\Z)|\A/(?:proc|dev|sys)/|\.(?:pem|key|p12|pfx|jks|kdbx?|ppk|keytab)\Z",
    re.IGNORECASE,
)
_PNG, _JPEG = b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff"
#: The endings whose file is read here, so one that is something else is refused.
_PROMISED = dict.fromkeys(("png", "jpg", "jpeg"), "a picture") | {"sor": "an OTDR trace"}
_CONTROL = re.compile(rb"[\x00-\x08\x0e-\x1a\x1c-\x1f\x7f]")


class FileError(ValueError):
    """A file that does not go in a case, with the sentence why."""


@dataclass(frozen=True)
class Keep:
    """What a routine asks of a file it keeps: its name, what else to hide, what to look for."""

    name: str = ""
    hide: tuple[str, ...] = ()
    mark: tuple[str, ...] = ()


@dataclass(frozen=True)
class CaseFile:
    name: str
    #: How the case shows it: ``otdr``, ``image``, ``text``, ``json`` or ``data``.
    kind: str
    mime: str
    data: bytes
    #: What it says, for an agent and for the feed.
    text: str
    #: What it says, for a routine's tests.
    values: tuple[tuple[str, str], ...]
    #: What it says, for the screen; the curve is read from the file when it is drawn.
    about: dict[str, Any]
    #: The device it came from; empty for one a person or a plugin gave.
    host: str = ""

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()

    @property
    def about_json(self) -> str:
        return json.dumps(self.about, separators=(",", ":"), ensure_ascii=False)

    @property
    def whole(self) -> str:
        """All it says, for a routine's tests: a text's own words, else :attr:`text`."""
        return readable(self.data) or "" if self.kind in ("text", "json") else self.text


def looks(data: bytes) -> bool:
    """Whether the first bytes are a trace's or a picture's."""
    return data.startswith((_PNG, _JPEG)) or otdr.is_trace(data)


def allowed(first: bytes) -> int:
    """How long an answer that starts so may be: a file's bound, or nothing past the usual one."""
    return MAX_DRAWN if looks(first) else 0


def clean_path(path: str) -> str:
    """The path of a file on a device, or why it is not asked for."""
    path = path.strip()
    if not _PATH.fullmatch(path) or ".." in path:
        raise FileError("path: letters, digits and . _ : / + @ = , ~ -, with no `..`")
    if _KEPT_APART.search(path):
        raise FileError("path: a key or a password file, which no case needs")
    if filetypes.is_program(path, b""):
        raise FileError("path: a program, which is not kept in a case")
    return path


def clean_name(name: str) -> str:
    """The last part of a name or a path, in letters, digits and ``. _ -``."""
    base = name.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    return re.sub(r"[^A-Za-z0-9._ -]", "_", base).strip(" .")[-120:]


def size_of(size: int) -> str:
    """A size in the words a person uses."""
    if size < 1024:
        return f"{size} bytes"
    return f"{size / 1024:.0f} KB" if size < 1024 * 1024 else f"{size / 1048576:.3g} MB"


def readable(data: bytes) -> str | None:
    """The text in ``data``, or None when it is not text."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            return None
    if data.startswith(b"%PDF-") or len(_CONTROL.findall(data[:65536])) * 200 > len(data[:65536]):
        return None
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")  # old equipment writes `Conexão` in one byte a letter
    return None if "\x00" in text else text


def of(
    name: str, data: bytes, keep: Keep | None = None, host: str = "", *, cut: bool = False
) -> CaseFile:
    """The file as a case keeps it; a :class:`FileError` for one it does not. ``cut``: it is only
    the first part of what the device said."""
    keep = keep or Keep()
    if not data:
        raise FileError("the file is empty")
    if cut:
        data = _first(data)
    if len(data) > MAX_BYTES:
        raise FileError(f"the file is larger than {size_of(MAX_BYTES)}")
    name = clean_name(_ended(keep.name, name) if keep.name else name)
    if filetypes.is_program(name, data):
        raise FileError("a program is not kept in a case")
    if otdr.is_trace(data):
        try:
            return replace(_trace(name or "trace.sor", data), host=host)
        except otdr.TraceError as exc:
            raise FileError(str(exc)) from None
    size = _png(data) or _jpeg(data)
    if size is not None:
        return replace(_picture(name, data, size), host=host)
    if (said := _PROMISED.get(filetypes.ending(name))) is not None:
        # A device that answers `no such file` in a `.sor` has not given a routine its numbers.
        raise FileError(f"it is not {said}, whatever its name says")
    text = readable(data)
    return replace(
        _text(name, data, text, keep, cut) if text is not None else _bytes(name, data), host=host
    )


def _ended(wanted: str, came: str) -> str:
    """The name a routine gives, with the ending the file came with when it gives none."""
    end = filetypes.ending(clean_name(came))
    return wanted if filetypes.ending(wanted) or not end else f"{wanted}.{end}"


def _picture(name: str, data: bytes, size: tuple[int, int]) -> CaseFile:
    width, height = size
    mime = "image/png" if data.startswith(_PNG) else "image/jpeg"
    name = name or ("picture.png" if mime == "image/png" else "picture.jpg")
    return CaseFile(
        name,
        "image",
        mime,
        data,
        f"Picture {name}, {width} by {height} pixels.",
        (("kind", "image"), ("name", name), ("size", str(len(data)))),
        {"label": "Picture", "icon": "image", "width": width, "height": height},
    )


def _bytes(name: str, data: bytes) -> CaseFile:
    kind = filetypes.recognise(name, data)
    name = name or "file.bin"
    return CaseFile(
        name,
        "data",
        "application/octet-stream",
        data,
        f"{name}: {kind.label.lower()}, {size_of(len(data))}. It is not text: people download it.",
        (("kind", "data"), ("name", name), ("size", str(len(data)))),
        {"label": kind.label, "icon": kind.icon, "sealed": True},
    )


def _text(name: str, data: bytes, text: str, keep: Keep, cut: bool = False) -> CaseFile:
    kind = filetypes.recognise(name, data)
    name = name or "file.txt"
    clean, hidden = hiding.hide(text, keep.hide)
    if hidden:
        data = clean.encode()
        if cut:
            data = _first(data)
            clean = data.decode("utf-8", "ignore")
        if len(data) > MAX_BYTES:  # what hides a short password is longer than it
            raise FileError(f"the file is larger than {size_of(MAX_BYTES)}")
    lines = clean.removesuffix("\n").split("\n")
    wanted = [(phrase, phrase.lower()) for phrase in keep.mark]
    marks = dict.fromkeys(keep.mark, 0)
    found: list[str] = []
    marked = 0
    for number, line in enumerate(lines, 1):
        low = line.lower()
        its = [phrase for phrase, small in wanted if small in low]
        for phrase in its:
            marks[phrase] += 1
        if its:
            marked += 1
            if len(found) < _SHOWN:
                found.append(f"  {number}: {line.strip()[:_LINE]}")
    counted = [f"{many} with “{phrase}”" for phrase, many in marks.items()]
    many = f"{len(lines)} line{'' if len(lines) == 1 else 's'}"
    said = ", ".join([f"{name}: {kind.label.lower()}, {many}", *counted])
    if cut:
        said += f"; cut at {size_of(MAX_BYTES)}, the rest was not read"
    if hidden:
        said += f"; {hidden} secret{'' if hidden == 1 else 's'} hidden"
    values = {
        "kind": "json" if kind.label == "JSON" else "text",
        "name": name,
        "size": str(len(data)),
        "lines": str(len(lines)),
        "marked": str(marked),
        "hidden": str(hidden),
    }
    about: dict[str, Any] = {"label": kind.label, "icon": kind.icon, "lines": len(lines)}
    about["hidden"] = hidden
    if radius := radiusview.of(clean):
        about |= {"label": "RADIUS", "icon": "users", "radius": radius.about}
        values |= radius.values
        found.insert(0, radius.text)
    if cut:
        about["cut"] = size_of(MAX_BYTES)
    if marks:
        about["marks"] = [[phrase, many] for phrase, many in marks.items()]
    return CaseFile(
        name,
        values["kind"],
        "application/octet-stream",
        data,
        "\n".join([f"{said}.", *found]),
        tuple(values.items()),
        about,
    )


def _first(data: bytes) -> bytes:
    """As many whole lines of ``data`` as a case keeps."""
    if len(data) <= MAX_BYTES:
        return data
    return data[: data.rfind(b"\n", 0, MAX_BYTES) + 1] or data[:MAX_BYTES]


def _png(data: bytes) -> tuple[int, int] | None:
    if not data.startswith(_PNG) or len(data) < 24 or data[12:16] != b"IHDR":
        return None
    width, height = struct.unpack(">II", data[16:24])
    return (int(width), int(height)) if width and height else None


def _jpeg(data: bytes) -> tuple[int, int] | None:
    """The size from the frame's header, past the segments that come before it."""
    at = 2
    while data.startswith(_JPEG) and at + 9 < len(data) and data[at] == 0xFF:
        marker, length = data[at + 1], int.from_bytes(data[at + 2 : at + 4], "big")
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[at + 5 : at + 9])
            return (int(width), int(height)) if width and height else None
        if length < 2:
            break
        at += 2 + length
    return None


def _trace(name: str, data: bytes) -> CaseFile:
    trace = otdr.read(data)
    worst, end = trace.worst, trace.end_km
    known = {
        "kind": "otdr",
        "name": name,
        "size": str(len(data)),
        "events": str(len(trace.events)),
        "wavelength_nm": f"{trace.wavelength_nm:g}",
        "end_km": None if end is None else f"{end:g}",
        "loss_db": None if trace.loss_db is None else f"{trace.loss_db:g}",
        "orl_db": None if trace.orl_db is None else f"{trace.orl_db:g}",
        "worst_km": None if worst is None else f"{worst.km:g}",
        "worst_loss_db": None if worst is None else f"{worst.loss_db:g}",
    }
    about = {
        "label": "OTDR trace",
        "icon": "pulse",
        "fibre": trace.fibre,
        "a_end": trace.a_end,
        "z_end": trace.z_end,
        "equipment": trace.equipment,
        "taken_at": trace.taken_at,
        "wavelength_nm": trace.wavelength_nm,
        "pulse_ns": trace.pulse_ns,
        "end_km": end,
        "loss_db": trace.loss_db,
        "orl_db": trace.orl_db,
        "events": len(trace.events),
        "worst": None if worst is None else {"km": worst.km, "loss_db": worst.loss_db},
    }
    values = tuple((k, v) for k, v in known.items() if v is not None)
    return CaseFile(name, "otdr", "application/octet-stream", data, _told(trace), values, about)


def drawn(data: bytes) -> dict[str, Any]:
    """The curve and the events, for the screen that draws a trace; nothing for a picture."""
    if not otdr.is_trace(data):
        return {}
    trace = otdr.read(data)
    return {
        "points": [list(point) for point in trace.points],
        "events": [vars(event) for event in trace.events],
        "end_km": trace.end_km,
    }


#: What each kind of event is called: told `reflection` alone, a model took a connector for the cut.
_WHAT = {
    "loss": "loss: a splice or a bend",
    "reflection": "reflection: a connector",
    "end": "the light ends here",
}


def _told(trace: otdr.Trace) -> str:
    """The trace in words: what an agent reads, and the feed's line."""
    ends = " to ".join(part for part in (trace.a_end, trace.z_end) if part)
    where = " ".join(part for part in (trace.fibre, f"({ends})" if ends else "") if part)
    when = f"{datetime.fromtimestamp(trace.taken_at, UTC):%Y-%m-%d %H:%M} UTC"
    facts = [f"{trace.wavelength_nm:g} nm", f"pulse {trace.pulse_ns} ns", f"taken {when}"]
    lines = [f"OTDR trace {where}".rstrip() + ": " + ", ".join(facts) + "."]
    if trace.end_km is not None:
        lines.append(
            f"The fibre ends at {spelled(trace.end_km)} km from where it was measured: a cut, when "
            "it is longer than that. The light went through all that is listed before it."
        )
    if trace.loss_db is not None:
        lines.append(f"Total loss {spelled(trace.loss_db)} dB.")
    if trace.events:
        lines.append("  km        loss dB   reflectance dB  what")
    for event in trace.events[:_TOLD]:
        back = "-" if event.reflectance_db is None else f"{event.reflectance_db:.1f}"
        lines.append(f"  {event.km:<9.3f} {event.loss_db:<9.2f} {back:<15} {_WHAT[event.kind]}")
    if len(trace.events) > _TOLD:
        lines.append(f"  … and {len(trace.events) - _TOLD} more")
    return "\n".join(lines)

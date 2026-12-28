"""A file a routine puts in a case: an OTDR trace or a picture, and nothing else (ADR #595).

A NOC engineer opens the VPN, then the equipment, then asks for the trace and copies it out, for
every fibre cut. A routine does it: it brings the file by SFTP, or a customer's plugin answers with
one. **What the file is comes from its bytes**, never from its name or from what the other side
calls it: a trace this appliance reads (`otdr.py`), a PNG or a JPEG. Anything else is refused and
its bytes are dropped, so a routine cannot be a way to copy a configuration or a key out of a
device.

A trace also answers: how far the fibre goes, what it loses and where, for the routine to test
(:attr:`CaseFile.values`) and for an agent to read (:attr:`CaseFile.text`).

Pure.
"""

from __future__ import annotations

import hashlib
import json
import re
import struct
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from netcorenoc.engine.noc import otdr
from netcorenoc.engine.noc.readings import spelled

__all__ = [
    "FIELDS",
    "MAX_BYTES",
    "MAX_IN_CASE",
    "CaseFile",
    "FileError",
    "allowed",
    "clean_path",
    "drawn",
    "looks",
    "of",
]

#: The largest file, and the most files one case keeps.
MAX_BYTES = 4 * 1024 * 1024
MAX_IN_CASE = 60
#: What a trace or a picture tells a routine, as ``step.field``.
FIELDS = frozenset(
    {
        "kind",
        "name",
        "size",
        "end_km",
        "loss_db",
        "orl_db",
        "events",
        "worst_km",
        "worst_loss_db",
        "wavelength_nm",
    }
)
#: The events said in words; the trace on the screen has all of them.
_TOLD = 40
_PATH = re.compile(r"[A-Za-z0-9._:/+ -]{1,250}")
_ENDS = re.compile(r"\.(sor|png|jpe?g)\Z", re.IGNORECASE)
_PNG, _JPEG = b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff"


class FileError(ValueError):
    """A file that does not go in a case, with the sentence why."""


@dataclass(frozen=True)
class CaseFile:
    name: str
    kind: str
    mime: str
    data: bytes
    #: What it says, for an agent and for the feed.
    text: str
    #: What it says, for a routine's tests.
    values: tuple[tuple[str, str], ...]
    #: What it says, for the screen; the curve is read from the file when it is drawn.
    about: dict[str, Any]

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()

    @property
    def about_json(self) -> str:
        return json.dumps(self.about, separators=(",", ":"), ensure_ascii=False)


def looks(data: bytes) -> bool:
    """Whether the first bytes are a trace's or a picture's."""
    return data.startswith((_PNG, _JPEG)) or otdr.is_trace(data)


def allowed(first: bytes) -> int:
    """How long an answer that starts so may be: a file's bound, or nothing past the usual one."""
    return MAX_BYTES if looks(first) else 0


def clean_path(path: str) -> str:
    """The path of a trace or a picture on a device, or why it is not asked for."""
    path = path.strip()
    if not _PATH.fullmatch(path) or ".." in path:
        raise FileError("path: letters, digits and . _ : / + -, with no `..`")
    if not _ENDS.search(path):
        raise FileError("path: an OTDR trace (.sor) or a picture (.png, .jpg)")
    return path


def of(name: str, data: bytes) -> CaseFile:
    """The file, when its bytes are a trace's or a picture's; else a :class:`FileError`."""
    if len(data) > MAX_BYTES:
        raise FileError(f"the file is larger than {MAX_BYTES // (1024 * 1024)} MiB")
    base = re.sub(r"[^A-Za-z0-9._ -]", "_", name.rsplit("/", 1)[-1]).strip(" .")[-120:]
    if otdr.is_trace(data):
        try:
            return _trace(base or "trace.sor", data)
        except otdr.TraceError as exc:
            raise FileError(str(exc)) from None
    size = _png(data) or _jpeg(data)
    if size is None:
        raise FileError("the file is not an OTDR trace, a PNG or a JPEG: it was not kept")
    width, height = size
    mime = "image/png" if data.startswith(_PNG) else "image/jpeg"
    name = base or ("picture.png" if mime == "image/png" else "picture.jpg")
    return CaseFile(
        name,
        "image",
        mime,
        data,
        f"Picture {name}, {width} by {height} pixels.",
        (("kind", "image"), ("name", name), ("size", str(len(data)))),
        {"width": width, "height": height},
    )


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


def _told(trace: otdr.Trace) -> str:
    """The trace in words: what an agent reads, and the feed's line."""
    ends = " to ".join(part for part in (trace.a_end, trace.z_end) if part)
    where = " ".join(part for part in (trace.fibre, f"({ends})" if ends else "") if part)
    when = f"{datetime.fromtimestamp(trace.taken_at, UTC):%Y-%m-%d %H:%M} UTC"
    facts = [f"{trace.wavelength_nm:g} nm", f"pulse {trace.pulse_ns} ns", f"taken {when}"]
    lines = [f"OTDR trace {where}".rstrip() + ": " + ", ".join(facts) + "."]
    if trace.end_km is not None:
        lines.append(f"The fibre ends at {spelled(trace.end_km)} km.")
    if trace.loss_db is not None:
        lines.append(f"Total loss {spelled(trace.loss_db)} dB.")
    if trace.events:
        lines.append("  km        loss dB   reflectance dB  what")
    for event in trace.events[:_TOLD]:
        back = "-" if event.reflectance_db is None else f"{event.reflectance_db:.1f}"
        lines.append(f"  {event.km:<9.3f} {event.loss_db:<9.2f} {back:<15} {event.kind}")
    if len(trace.events) > _TOLD:
        lines.append(f"  … and {len(trace.events) - _TOLD} more")
    return "\n".join(lines)

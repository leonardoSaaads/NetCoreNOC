"""An OTDR trace as a line card writes one (Telcordia SR-4731), for the tests that read it.

Made here byte by byte, from the standard's own layout, so that no vendor's file and no customer's
fibre is in the repository. ``issue`` 2 is what is written today; 1 is what old equipment left.
"""

from __future__ import annotations

import struct
from collections.abc import Sequence

INDEX, TICK_KM = 1.4682, 1e-4 * 0.299792458 / 1.4682
#: (km, loss dB, reflectance dB, code): a splice, a connector, and where the fibre ends.
EVENTS = (
    (12.5, 0.12, 0.0, "0F9999LS"),
    (31.4, 1.85, -52.0, "1F9999LS"),
    (47.2, 3.0, -14.0, "1E9999LS"),
)


def _text(words: str) -> bytes:
    return words.encode("latin-1") + b"\0"


def sor(
    events: Sequence[tuple[float, float, float, str]] = EVENTS,
    *,
    issue: int = 2,
    fibre: str = "SPO-JDI F1",
    ends: tuple[str, str] = ("SPO", "JDI"),
    loss_db: float = 11.9,
    samples: int = 6000,
    step_km: float = 0.01,
    wavelength: int = 16110,
) -> bytes:
    """A whole file: the blocks a reader looks for, one it does not know, and their map."""
    new = issue == 2
    general = b"EN" + _text("CABLE-1") + _text(fibre)
    general += struct.pack("<HH", 652, wavelength // 10) if new else struct.pack("<H", 652)
    general += _text(ends[0]) + _text(ends[1])
    spacing = round(step_km / (1e-8 * 0.299792458 / INDEX))
    fixed = struct.pack("<I2sH", 1_798_000_000, b"km", wavelength)
    fixed += bytes(8 if new else 4)
    fixed += struct.pack("<HHII", 1, 1000, spacing, samples)
    fixed += struct.pack("<I", round(INDEX * 1e5))
    keyed = struct.pack("<H", len(events))
    for n, (km, loss, back, code) in enumerate(events, 1):
        keyed += struct.pack(
            "<HIhhi", n, round(km / TICK_KM), 190, round(loss * 1000), round(back * 1000)
        )
        keyed += code.encode() + (bytes(20) if new else b"") + _text("")
    keyed += struct.pack("<iIIHII", round(loss_db * 1000), 0, 0, 32_000, 0, 0)
    end = min(e[0] for e in events) if not events else events[-1][0]
    curve = [
        min(60000, round(20000 + i * step_km * 200)) if i * step_km < end else 60000
        for i in range(samples)
    ]
    data = struct.pack("<IHIH", samples, 1, samples, 1000) + struct.pack(f"<{samples}H", *curve)
    blocks = {
        "GenParams": general,
        "SupParams": _text("Lab") + _text("OTDR-1"),
        "FxdParams": fixed,
        "KeyEvents": keyed,
        "DataPts": data,
        "LabPrivate": b"\1\2\3",
        "Cksum": struct.pack("<H", 0),
    }
    body, listed = b"", b""
    for name, held in blocks.items():
        whole = (_text(name) if new else b"") + held
        body += whole
        listed += _text(name) + struct.pack("<HI", issue * 100, len(whole))
    head = b"Map\0" if new else b""
    size = len(head) + 8 + len(listed)
    return head + struct.pack("<HIH", issue * 100, size, len(blocks) + 1) + listed + body

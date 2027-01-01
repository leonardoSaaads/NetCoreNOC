"""An OTDR trace and the files a case takes (ADR #595): what is read, and what is refused."""

from __future__ import annotations

import random
import struct

import pytest

import sor
from netcorenoc.engine.noc import casefiles, otdr

#: The smallest PNG header a size is read from, and a JPEG up to its frame.
PNG = (
    b"\x89PNG\r\n\x1a\n"
    + struct.pack(">I", 13)
    + b"IHDR"
    + struct.pack(">II", 640, 360)
    + b"\0" * 9
)
JPEG = b"\xff\xd8\xff\xe0\x00\x04ab\xff\xc0\x00\x11\x08" + struct.pack(">HH", 360, 640) + b"\0" * 12


@pytest.mark.parametrize("issue", [1, 2])
def test_a_trace_says_where_the_fibre_ends_and_what_it_loses(issue: int) -> None:
    trace = otdr.read(sor.sor(issue=issue))
    assert (trace.fibre, trace.a_end, trace.z_end) == ("SPO-JDI F1", "SPO", "JDI")
    assert trace.equipment == "Lab OTDR-1"
    assert (trace.wavelength_nm, trace.pulse_ns, trace.loss_db) == (1611.0, 1000, 11.9)
    assert [(round(e.km, 1), e.kind) for e in trace.events] == [
        (12.5, "loss"),
        (31.4, "reflection"),
        (47.2, "end"),
    ]
    assert trace.end_km == pytest.approx(47.2, abs=0.01)
    assert trace.worst is not None and trace.worst.loss_db == 1.85
    assert len(trace.points) <= 2 * otdr.BUCKETS
    assert trace.points[-1][0] < 60, "the noise far past the end is not drawn"


def test_nanometres_where_tenths_belong_are_understood() -> None:
    assert otdr.read(sor.sor(wavelength=1550)).wavelength_nm == 1550.0


def test_a_damaged_trace_is_a_sentence_and_never_anything_else() -> None:
    """A device's bytes are not believed: cut, stretched or scrambled, they say why."""
    whole = sor.sor(samples=800)
    rng = random.Random(595)
    for _ in range(1500):
        data = bytearray(whole)
        for _ in range(rng.randint(1, 6)):
            data[rng.randrange(min(len(data), 700))] = rng.randrange(256)
        cut = bytes(data[: rng.randrange(len(data))]) if rng.random() < 0.3 else bytes(data)
        try:
            otdr.read(cut)
        except otdr.TraceError as exc:
            assert str(exc)


def test_what_a_file_is_comes_from_its_bytes() -> None:
    trace = casefiles.of("/harddisk:/otdr/SPO_RX.sor", sor.sor())
    assert (trace.kind, trace.name) == ("otdr", "SPO_RX.sor")
    known = dict(trace.values)
    assert known["end_km"].startswith("47.2") and known["worst_loss_db"] == "1.85"
    assert "The fibre ends at 47.2" in trace.text and set(known) <= casefiles.FIELDS
    # Told `reflection` and no more, a model took the connector at 31.4 km for the cut.
    assert "reflection: a connector" in trace.text and "the light ends here" in trace.text

    for data, mime in ((PNG, "image/png"), (JPEG, "image/jpeg")):
        picture = casefiles.of("trace.sor", data)
        assert (picture.kind, picture.mime) == ("image", mime)
        assert (picture.about["width"], picture.about["height"]) == (640, 360)

    for data in (
        b"hostname core-1\nusername noc secret 5 x\n",
        b"<svg onload=x>",
        b"%PDF-1.7",
    ):
        with pytest.raises(casefiles.FileError, match="not an OTDR trace"):
            casefiles.of("trace.sor", data)
    with pytest.raises(casefiles.FileError, match="larger than"):
        casefiles.of("a.png", PNG + bytes(casefiles.MAX_BYTES))
    assert casefiles.of('../x"y\n.png', PNG).name == "x_y_.png", "a name that is only a name"


@pytest.mark.parametrize(
    "path",
    ["/etc/passwd", "/otdr/../../etc/shadow.sor", "/otdr/a.sor;reboot", "x.sor\n", "a.svg", ""],
)
def test_a_path_that_is_not_asked_for(path: str) -> None:
    with pytest.raises(casefiles.FileError, match=r"path:"):
        casefiles.clean_path(path if path != "x.sor\n" else "x\n.sor")

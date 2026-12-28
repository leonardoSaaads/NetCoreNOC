"""The kinds of file a case shows by name: a table, one line each (ADR #602).

**Any file may go in a case.** This table only gives one a name and an icon, so adding a kind is
adding a line, never a module; a file of no kind here is kept and handed over all the same. What a
file *is* — text to read here, a picture, bytes to download — comes from its bytes
(`casefiles.py`). What reads a binary format is a customer's plugin, which is given the file
(`docs/plugins.md`).

One thing is refused: a **program**. A case is opened on an engineer's own computer, and a file
that runs on a double click is not evidence of a fault.

Pure.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["TYPES", "FileType", "ending", "is_program", "recognise"]


@dataclass(frozen=True)
class FileType:
    label: str
    #: Its icon in the console (`ui/app/widgets/icons.js`).
    icon: str
    endings: tuple[str, ...]
    #: How its bytes may start, for a format that says so.
    starts: tuple[bytes, ...] = ()


TYPES: tuple[FileType, ...] = (
    FileType(
        "Packet capture",
        "network",
        ("pcapng", "pcap", "cap"),
        (b"\n\r\r\n", b"\xd4\xc3\xb2\xa1", b"\xa1\xb2\xc3\xd4", b"\x4d\x3c\xb2\xa1"),
    ),
    FileType("Routing data (MRT)", "router", ("mrt", "bgpdump")),
    FileType("Configuration", "settings", ("conf", "cfg", "config", "rsc", "set", "ini", "yang")),
    FileType("Backup", "database", ("backup", "bak", "bkp", "cbk")),
    FileType("Log", "doc", ("log", "syslog")),
    FileType("JSON", "code", ("json", "jsonl", "ndjson", "geojson")),
    FileType("XML", "code", ("xml",)),
    FileType("YAML", "code", ("yaml", "yml")),
    FileType("Table", "sheet", ("csv", "tsv")),
    FileType(
        "Archive",
        "box",
        ("zip", "tar", "tgz", "gz", "bz2", "xz", "zst", "7z"),
        (b"PK\x03\x04", b"\x1f\x8b", b"BZh", b"\xfd7zXZ\x00", b"\x28\xb5\x2f\xfd", b"7z\xbc\xaf"),
    ),
    FileType("PDF", "doc", ("pdf",), (b"%PDF-",)),
    FileType("Text", "doc", ("txt", "text", "out", "md")),
)
_BY_ENDING = {end: kind for kind in TYPES for end in kind.endings}
_OTHER = FileType("File", "doc", ())

#: What a computer runs, or a browser opens as a page, when somebody double-clicks it.
_PROGRAMS = frozenset(
    {"exe", "msi", "msix", "com", "scr", "pif", "bat", "cmd", "ps1", "psm1", "vbs", "vbe", "js"}
    | {"jse", "wsf", "wsh", "hta", "lnk", "url", "reg", "cpl", "jar", "app", "dmg", "pkg"}
    | {"command", "desktop", "html", "htm", "xhtml", "mhtml", "svg"}
)
_RUNS = (b"MZ", b"\x7fELF", b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"#!")


def ending(name: str) -> str:
    """What comes after a name's last dot, small; empty when nothing does."""
    return name.rpartition(".")[2].lower() if "." in name.strip(".") else ""


def is_program(name: str, data: bytes) -> bool:
    return ending(name) in _PROGRAMS or data.startswith(_RUNS)


def recognise(name: str, data: bytes) -> FileType:
    """What a file is called: by how its bytes start, else by its name's ending."""
    for kind in TYPES:
        if kind.starts and data.startswith(kind.starts):
            return kind
    return _BY_ENDING.get(ending(name), _OTHER)

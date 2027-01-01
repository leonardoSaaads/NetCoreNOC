"""Build the built-in trap pack from vendors' MIB files (v0.24.0, ADR #400).

    python tools/trappack_build.py [--keep <pack-dir>] <out-dir> <mib-root> [<mib-root> ...]

Reads SMIv1/SMIv2 MIB modules as text and writes three gzipped TSVs into `<out-dir>`:

* `trappack.tsv.gz` — every NOTIFICATION-TYPE and TRAP-TYPE of a network vendor or a standard
  module, resolved to its numeric OID: `oid  name  module  vendor  severity`. `severity` is
  `netcorenoc.ingest.vocabulary.trappack.grade(name)` — a published category table, not the vendor's
  word — and empty where no category applies.
* `trapobjects.tsv.gz` — every leaf OBJECT-TYPE of a module that declares notifications, and every
  object a notification lists in OBJECTS/VARIABLES: `oid  name  module`, sorted by OID — the
  varbinds those traps carry, named by the module that DEFINES each.
* `trapcolumns.tsv.gz` — what the values of a trap are for (ADR #620): `oid  role  values`. The role
  is `place` (a slot, a port, an ONT), `name` (of a port, of a module), `varies` (a time, a sequence
  number, an operational state), `device` (its own serial), `severity` or `state`; the last two
  carry what the MIB says each number stands for, `2=major 6=cleared`.

`--keep` adds to an earlier pack instead of replacing it: a collection drops a module now and then,
and a name already shipped is not taken away. Of the objects it adds the ones a notification lists.

The MIB files are the vendors' own modules; the ones this release was built from are the LibreNMS
collection (https://github.com/librenms/librenms, `mibs/`). **A development tool**: the appliance
never parses a MIB at runtime; it reads the two files this writes.

The parser is deliberately small. It does not validate a module or follow IMPORTS to a file; it
needs the `::= { parent n }` assignments and the numbers a SYNTAX or a textual convention names, and
resolves names against the module first and every module second. A name it cannot resolve to a
numeric root is dropped rather than guessed, and the count dropped is printed to stderr.
"""

from __future__ import annotations

import gzip
import re
import sys
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from netcorenoc.ingest.vocabulary import known_oids, trappack

ROOTS = {
    "ccitt": "0",
    "zeroDotZero": "0.0",
    "iso": "1",
    "joint-iso-ccitt": "2",
    "org": "1.3",
    "dod": "1.3.6",
    "internet": "1.3.6.1",
    "directory": "1.3.6.1.1",
    "mgmt": "1.3.6.1.2",
    "mib-2": "1.3.6.1.2.1",
    "transmission": "1.3.6.1.2.1.10",
    "experimental": "1.3.6.1.3",
    "private": "1.3.6.1.4",
    "enterprises": "1.3.6.1.4.1",
    "security": "1.3.6.1.5",
    "snmpV2": "1.3.6.1.6",
    "snmpDomains": "1.3.6.1.6.1",
    "snmpProxys": "1.3.6.1.6.2",
    "snmpModules": "1.3.6.1.6.3",
}

#: The enterprises the pack carries: network equipment a NOC receives traps from. Anything else
#: under `enterprises` — HVAC, RAID controllers, mail appliances that happen to sit in the same MIB
#: collection — is left out, and every non-enterprise (standard, IETF) notification is kept.
NETWORK_VENDORS = frozenset(
    {
        9,
        11,
        193,
        637,
        664,
        890,
        1271,
        1588,
        1916,
        2011,
        2352,
        2544,
        2636,
        3320,
        3607,
        3709,
        3902,
        4874,
        4881,
        5504,
        5875,
        6141,
        6296,
        6321,
        6486,
        6527,
        7483,
        8886,
        10072,
        11863,
        12356,
        13464,
        14179,
        14988,
        17409,
        25461,
        25506,
        30065,
        34592,
        37950,
        40418,
        42229,
    }
)

MACROS = (
    "OBJECT IDENTIFIER|MODULE-IDENTITY|OBJECT-IDENTITY|OBJECT-TYPE|NOTIFICATION-TYPE|"
    "OBJECT-GROUP|NOTIFICATION-GROUP|MODULE-COMPLIANCE|AGENT-CAPABILITIES"
)
ASSIGN = re.compile(
    rf"(?<![\w-])([a-zA-Z][\w-]*)\s+({MACROS})\b(.*?)::=\s*\{{([^}}]*)\}}", re.DOTALL
)
TRAP_V1 = re.compile(r"(?<![\w-])([a-zA-Z][\w-]*)\s+TRAP-TYPE\b(.*?)::=\s*(\d+)", re.DOTALL)
MODULE = re.compile(r"(?<![\w-])([A-Z][\w-]*)\s+DEFINITIONS\s*::=\s*BEGIN")
STRING = re.compile(r'"[^"]*"', re.DOTALL)
IMPORTS = re.compile(r"\bIMPORTS\b.*?;", re.DOTALL)
EXPORTS = re.compile(r"\bEXPORTS\b.*?;", re.DOTALL)
COMMENT = re.compile(r"--.*?(--|$)", re.MULTILINE)
LIST = re.compile(r"\b(?:OBJECTS|VARIABLES)\s*\{([^}]*)\}")
ENTERPRISE = re.compile(r"\bENTERPRISE\s+([a-zA-Z][\w-]*)")
STATUS = re.compile(r"\bSTATUS\s+(\w+)")
ARC = re.compile(r"^(?:([a-zA-Z][\w-]*)\((\d+)\)|(\d+)|([a-zA-Z][\w-]*))$")

ENUM = re.compile(r"\bSYNTAX\s+INTEGER\s*\{([^}]*)\}")
REFERS = re.compile(r"\bSYNTAX\s+([A-Z][\w-]*)")
CONVENTION = re.compile(
    r"(?<![\w-])([A-Z][\w-]*)\s*::=\s*(?:TEXTUAL-CONVENTION\b(?:(?!::=).)*?SYNTAX\s+)?"
    r"INTEGER\s*\{([^}]*)\}",
    re.DOTALL,
)
ITEM = re.compile(r"([a-zA-Z][\w-]*)\s*\(\s*(-?\d+)\s*\)")

#: Notifications whose module no open collection carries, from its public listing: `name: (OID,
#: objects)`. HUAWEI-XPON-TRAP-MIB (https://mibs.observium.org/mib/HUAWEI-XPON-TRAP-MIB/), the traps
#: of the MA5600T and MA5800 OLTs: one family for each of their two configuration modes.
LISTED_MODULE = "HUAWEI-XPON-TRAP-MIB"
_PON = ("hwFrameIndex", "hwSlotIndex", "hwPortIndex")
_ONT = (*_PON, "hwGponDeviceOntObjectIndex")
_ONT_PROFILE = (*_PON, "hwGponDeviceOntIndex")
_XPON, _PROFILE = "1.3.6.1.4.1.2011.5.100.1.1.31.2", "1.3.6.1.4.1.2011.6.128.1.1.12.2.2.0"
LISTED: dict[str, tuple[str, tuple[str, ...]]] = {
    "hwGponOltLOSAlarmTrap": (f"{_XPON}.1.0.1", _PON),
    "hwGponOltLOSRecoverAlarmTrap": (f"{_XPON}.1.0.2", _PON),
    "hwGponOltTFlarmTrap": (f"{_XPON}.1.0.3", _PON),
    "hwGponOntLOFRecoverAlarmTrap": (f"{_XPON}.2.0.11", _ONT),
    "hwGponOntLOSAlarmTrap": (f"{_XPON}.2.0.12", _ONT),
    "hwGponOntLOSRecoverAlarmTrap": (f"{_XPON}.2.0.13", _ONT),
    "hwGponOntDGAlarmTrap": (f"{_XPON}.2.0.18", _ONT),
    "hwGponProfOntSFAlarmTrap": (f"{_PROFILE}.8", _ONT_PROFILE),
    "hwGponProfOntLOSAlarmTrap": (f"{_PROFILE}.12", _ONT_PROFILE),
    "hwGponProfOntLOSRecoverAlarmTrap": (f"{_PROFILE}.13", _ONT_PROFILE),
    "hwGponProfOntDGAlarmTrap": (f"{_PROFILE}.18", _ONT_PROFILE),
    "hwGponProfOntDGRecoverAlarmTrap": (f"{_PROFILE}.19", _ONT_PROFILE),
    "hwEponProfOntDGAlarmTrap": (f"{_PROFILE}.263", _ONT_PROFILE),
    "hwEponProfOntDGRecoverAlarmTrap": (f"{_PROFILE}.264", _ONT_PROFILE),
}
#: The objects of theirs no module here defines: HUAWEI-GPON-MIB's and HUAWEI-XPON-MIB's.
LISTED_OBJECTS = {
    "hwGponDeviceOntObjectIndex": ("HUAWEI-GPON-MIB", "1.3.6.1.4.1.2011.5.100.1.1.1.5.1.1"),
    "hwGponDeviceOntIndex": ("HUAWEI-XPON-MIB", "1.3.6.1.4.1.2011.6.128.1.1.2.43.1.1"),
}

#: What an object's name says its value is for, read as `trappack.words` splits it. A place is a
#: part of the equipment, a service on it, or the index of a row. What varies differs between a
#: fault and its recovery, so it names nothing. A TCP port is not a place, nor is the row of a log.
_PART = (
    r"frame|shelf|rack|chassis|unit|stack|slot|sub ?slot|sub ?card|board|card|module|pon|port|line|"
    r"olt|onu|ont|llid|uni|eth ?port|channel|trunk|lane"
)
_SERVICE = r"(?:svc|cust|sdp|vc|vpls|lag|lsp|tunnel|ring|domain|process|area|instance|vlan|vr|vrf)"
PLACE = re.compile(
    rf"\b(?:{_PART})(?: ?(?:index|id|no|num|number|idx|instance))?$|"
    rf"\b{_SERVICE} id$|\bindex$|\bencap value$"
)
NOT_PLACE = re.compile(
    r"\b(?:event|log|alarm|trap|history|notif|notification|buffer) index$|\bnumber of\b|\baffect|"
    r"\b(?:tcp|udp|src|source|dst|dest|destination|server|nat|inet|l4|service|http|radius)\b"
    r".* port$"
)
NAMED = re.compile(
    rf"\b(?:{_PART}|if|interface|physical|entity|object|resource|sensor|fan|power|ring|domain|lag|"
    r"tunnel|vsi|vrf|peer|ap) (?:name|descr|alias)$"
)
VARIES = re.compile(
    r"\b(?:time|time ?stamp|date|date ?time|up ?time|trap counter|alarm counter|"
    r"(?:seq|sequence|ordinal)(?: ?(?:no|num|number))?)$"
)
STATUS = re.compile(r"\b(?:state|status)$")
DEVICE = re.compile(
    r"^sys (?:name|descr)$|\b(?:sys|global|chassis) (?:serial|mac address)$|^pan serial$"
)
LEVEL = re.compile(r"\b(?:severity|severity level|al(?:ar)?m notif code)$")
STATUS_OF = re.compile(r"\b(?:alarm|trap|violation|overload) (?:state|status)$")
#: The X.733 word each label stands for, by its first word: `criticalServiceAffecting`.
SPELLED = {
    "critical": "critical",
    "major": "major",
    "minor": "minor",
    "warning": "warning",
    "clear": "cleared",
    "cleared": "cleared",
}


def role(name: str, values: dict[str, str]) -> tuple[str, str] | None:
    """`(role, values)` of an object a trap carries, by its name and the numbers its MIB names."""
    said = trappack.words(name)
    spelled = {n: SPELLED.get(trappack.words(label).split(" ")[0]) for n, label in values.items()}
    known = {n: word for n, word in spelled.items() if word}
    over = {n: word for n, word in known.items() if word == "cleared"}
    if re.search(r"\blast\b", said):
        return None
    if LEVEL.search(said) and len(set(known.values())) >= 3:
        return "severity", " ".join(f"{n}={w}" for n, w in sorted(known.items(), key=by_number))
    if STATUS_OF.search(said) and over:
        return "state", " ".join(f"{n}={w}" for n, w in sorted(over.items(), key=by_number))
    if DEVICE.search(said):
        return "device", ""
    if VARIES.search(said) or (values and STATUS.search(said)):
        return "varies", ""
    if PLACE.search(said) and not NOT_PLACE.search(said):
        return "place", ""
    return ("name", "") if NAMED.search(said) else None


def by_number(item: tuple[str, str]) -> int:
    return int(item[0])


def clean(text: str) -> str:
    """The module with its strings blanked and its comments removed — `::=` inside a
    DESCRIPTION is prose, and a `--` inside a string is not a comment."""
    return COMMENT.sub("", STRING.sub('""', text))


def modules(text: str) -> Iterator[tuple[str, str]]:
    """`(module name, body)` for each module in a file — some files hold several."""
    marks = list(MODULE.finditer(text))
    for i, mark in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        # The IMPORTS list names macros ("MODULE-IDENTITY, OBJECT-TYPE FROM …"), which would read
        # as the start of an assignment and swallow the module's first real one.
        yield mark.group(1), EXPORTS.sub(" ", IMPORTS.sub(" ", text[mark.end() : end]))


LEAF = re.compile(r"\bSYNTAX\s+(SEQUENCE\b|[A-Z][\w-]*Entry\b)")


class Tree:
    """Every `name ::= { parent arcs }` seen, resolvable to a numeric OID."""

    def __init__(self) -> None:
        self.local: dict[tuple[str, str], tuple[str, list[str]]] = {}
        self.anywhere: dict[str, tuple[str, str, list[str]]] = {}
        #: The same by the folder it stands in. Two vendors ship a `HUAWEI-MIB`: 3Com's, under its
        #: own enterprise, and Huawei's; a module's neighbours are the ones it was written with.
        self.near: dict[tuple[str, str], tuple[str, str, list[str]]] = {}
        self.folder: dict[str, str] = {}
        self.memo: dict[tuple[str, str], str | None] = {}
        self.leaves: set[tuple[str, str]] = set()
        self.trap_modules: set[str] = set()
        #: The numbers an object names, or the textual convention that names them.
        self.values: dict[tuple[str, str], dict[str, str] | str] = {}
        self.conventions: dict[str, dict[str, dict[str, str]]] = {}

    def describe(self, module: str, name: str, inner: str) -> None:
        if listed := ENUM.search(inner):
            self.values[(module, name)] = {n: label for label, n in ITEM.findall(listed.group(1))}
        elif refers := REFERS.search(inner):
            self.values[(module, name)] = refers.group(1)

    def named(self, module: str, name: str) -> dict[str, str]:
        """What each number of an object stands for; empty when its MIB names none."""
        found = self.values.get((self.home(module, name), name), {})
        if not isinstance(found, str):
            return found
        # Two modules give `AlarmSeverity` different numbers: the object's own, or nobody's word.
        by_module = self.conventions.get(found, {})
        if (own := by_module.get(self.home(module, name))) is not None:
            return own
        first, *others = by_module.values() or [{}]
        return first if all(other == first for other in others) else {}

    def add(self, module: str, name: str, value: str) -> None:
        parts = value.split()
        if not parts:
            return
        head, arcs = parts[0], []
        first = ARC.match(head)
        if first and first.group(2):
            head, arcs = first.group(1), [first.group(2)]
        elif first and first.group(3):
            head, arcs = "", [first.group(3)]
        for part in parts[1:]:
            m = ARC.match(part)
            if not m or m.group(4):
                return
            arcs.append(m.group(2) or m.group(3))
        self.local[(module, name)] = (head, arcs)
        self.near.setdefault((self.folder.get(module, ""), name), (module, head, arcs))
        self.anywhere.setdefault(name, (module, head, arcs))

    def _beyond(self, module: str, name: str) -> tuple[str, str, list[str]] | None:
        """A name `module` does not define: its neighbours' first, then anybody's."""
        return self.near.get((self.folder.get(module, ""), name)) or self.anywhere.get(name)

    def home(self, module: str, name: str) -> str:
        """The module that DEFINES `name` as seen from `module`."""
        if (module, name) in self.local:
            return module
        hit = self._beyond(module, name)
        return hit[0] if hit else module

    def oid(self, module: str, name: str, depth: int = 0) -> str | None:
        if name in ROOTS:
            return ROOTS[name]
        key = (module, name)
        if key in self.memo:
            return self.memo[key]
        if depth > 64:
            return None
        found = self.local.get(key)
        where = module
        if found is None:
            hit = self._beyond(module, name)
            if hit is None:
                return None
            where, found = hit[0], (hit[1], hit[2])
        head, arcs = found
        base = "" if head == "" else self.oid(where, head, depth + 1)
        out = None if base is None else ".".join(x for x in (base, *arcs) if x)
        self.memo[key] = out
        return out


def scan(roots: list[Path]) -> tuple[Tree, list[tuple[str, str, str, str, list[str]]]]:
    """Parse every file under `roots`. Returns the tree and the notifications found, as
    `(module, name, kind, where, objects)` — `where` is the parent value or the v1 enterprise."""
    tree = Tree()
    found: list[tuple[str, str, str, str, list[str]]] = []
    for root in roots:
        for path in sorted(p for p in root.rglob("*") if p.is_file()):
            try:
                text = clean(path.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            for module, body in modules(text):
                tree.folder[module] = str(path.parent)
                for m in CONVENTION.finditer(body):
                    named = {n: label for label, n in ITEM.findall(m.group(2))}
                    tree.conventions.setdefault(m.group(1), {})[module] = named
                for m in ASSIGN.finditer(body):
                    name, macro, inner, value = m.groups()
                    tree.add(module, name, value)
                    if macro == "OBJECT-TYPE" and not LEAF.search(inner):
                        tree.leaves.add((module, name))
                        tree.describe(module, name, inner)
                    if macro == "NOTIFICATION-TYPE":
                        tree.trap_modules.add(module)
                        status = STATUS.search(inner)
                        if status and status.group(1) == "obsolete":
                            continue
                        objs = LIST.search(inner)
                        names = [o.strip() for o in objs.group(1).split(",")] if objs else []
                        found.append((module, name, "v2", "", [o for o in names if o]))
                for m in TRAP_V1.finditer(body):
                    name, inner, number = m.groups()
                    ent = ENTERPRISE.search(inner)
                    if not ent:
                        continue
                    tree.trap_modules.add(module)
                    objs = LIST.search(inner)
                    names = [o.strip() for o in objs.group(1).split(",")] if objs else []
                    found.append((module, name, f"v1:{ent.group(1)}:{number}", "", names))
    return tree, found


def listed_traps(tree: Tree) -> list[tuple[str, str, str, str, list[str]]]:
    """:data:`LISTED` as `scan` returns a notification, its objects resolved beside Huawei's own."""
    beside = tree.folder.get("HUAWEI-DEVICE-MIB", "")
    tree.folder[LISTED_MODULE] = beside
    for name, (module, oid) in LISTED_OBJECTS.items():
        arcs = oid.split(".")
        tree.local.setdefault((module, name), ("", arcs))
        tree.near.setdefault((beside, name), (module, "", arcs))
    return [
        (LISTED_MODULE, name, f"at:{oid}", "", list(objects))
        for name, (oid, objects) in LISTED.items()
    ]


def carried(oid: str) -> bool:
    """A standard OID, or one under a network vendor's enterprise."""
    if not oid.startswith(known_oids.ENTERPRISE_PREFIX):
        return True
    number = oid.removeprefix(known_oids.ENTERPRISE_PREFIX).split(".", 1)[0]
    return number.isdigit() and int(number) in NETWORK_VENDORS


def by_oid(row: tuple[str, ...]) -> list[int]:
    return [int(a) for a in row[0].split(".")]


def write(path: Path, rows: list[tuple[str, ...]]) -> None:
    """Deterministic gzip (no name, no mtime), so an unchanged pack rebuilds to the same bytes."""
    body = "".join("\t".join(r) + "\n" for r in sorted(rows, key=by_oid)).encode("utf-8")
    with path.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, filename="") as gz:
        gz.write(body)


def read(path: Path) -> dict[str, tuple[str, ...]]:
    """The rows of a file this tool wrote, by OID."""
    rows = gzip.decompress(path.read_bytes()).decode("utf-8").splitlines()
    return {row.split("\t", 1)[0]: tuple(row.split("\t")) for row in rows}


def graded(rows: list[tuple[str, ...]]) -> list[tuple[str, ...]]:
    """Every notification with its severity: read from its name, and from the opposite its own
    module declares. The ones kept from an earlier pack are graded again, by the table of today."""
    declared: dict[str, set[str]] = {}
    for _oid, name, module, *_rest in rows:
        declared.setdefault(module, set()).add(name)
    return [
        (oid, name, module, vendor, "cleared")
        if trappack.ends_its_opposite(name, declared[module])
        else (oid, name, module, vendor, trappack.grade(name) or "")
        for oid, name, module, vendor, *_rest in rows
    ]


def main(argv: list[str]) -> int:
    kept = None
    if argv[1:2] == ["--keep"]:
        kept, argv = Path(argv[2]), [argv[0], *argv[3:]]
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    out, roots = Path(argv[1]), [Path(a) for a in argv[2:]]
    tree, found = scan(roots)
    found += listed_traps(tree)
    notes = read(kept / "trappack.tsv.gz") if kept else {}
    objects = read(kept / "trapobjects.tsv.gz") if kept else {}
    columns = read(kept / "trapcolumns.tsv.gz") if kept else {}
    dropped = 0
    for module, name, kind, _where, listed in found:
        if kind == "v2":
            oid = tree.oid(module, name)
        elif kind.startswith("at:"):
            oid = kind.removeprefix("at:")
        else:
            _v1, ent, number = kind.split(":")
            base = tree.oid(module, ent)
            # RFC 3584 §3.1: a v1 trap's v2 OID is enterprise.0.specific-trap.
            oid = None if base is None else f"{base}.0.{number}"
        if oid is None or not oid.startswith("1."):
            dropped += 1
            continue
        if not carried(oid):
            continue
        vendor = known_oids.vendor_of(oid) or "standard"
        notes[oid] = (oid, name, module, vendor, "")
        for obj in listed:
            at = tree.oid(module, obj)
            if at is not None and carried(at):
                objects.setdefault(at, (at, obj, tree.home(module, obj)))
                if use := role(obj, tree.named(module, obj)):
                    columns[at] = (at, *use)
    for module, name in sorted(tree.leaves) if kept is None else ():
        if module in tree.trap_modules:
            at = tree.oid(module, name)
            if at is not None and carried(at):
                objects.setdefault(at, (at, name, module))
    out.mkdir(parents=True, exist_ok=True)
    write(out / "trappack.tsv.gz", graded(list(notes.values())))
    write(out / "trapobjects.tsv.gz", list(objects.values()))
    write(out / "trapcolumns.tsv.gz", list(columns.values()))
    print(
        f"{len(notes)} notifications, {len(objects)} objects, {len(columns)} columns, "
        f"{dropped} unresolved",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

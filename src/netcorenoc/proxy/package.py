"""The proxy as one file: ``netcorenoc-proxy.pyz``, built from this appliance's own code (ADR #512).

A Python zip application: the modules the proxy runs and nothing else, so a customer's host
downloads one file of a few dozen kilobytes — not the appliance, its database driver or its SNMP
stack — and runs it with ``python3 netcorenoc-proxy.pyz``. Built in memory, byte for byte the same
for the same code (fixed timestamps, sorted entries), so its SHA-256 is stable and the console can
show it for the administrator to compare.
"""

from __future__ import annotations

import hashlib
import io
import zipfile
from functools import cache
from importlib import resources

__all__ = ["MODULES", "PACKAGING", "build", "packaging_file", "readme", "sha256"]

#: Every module the proxy imports, as paths inside the package. `tests/proxy` asserts that these
#: import the standard library and one another alone.
MODULES = (
    "__init__.py",
    "ingest/__init__.py",
    "ingest/pipeline/__init__.py",
    "ingest/pipeline/rawrecord.py",
    "ingest/pipeline/spool.py",
    "ingest/wire/__init__.py",
    "ingest/wire/ber.py",
    "ingest/wire/echo.py",
    "ingest/wire/libcrypto.py",
    "ingest/wire/reading.py",
    "ingest/wire/snmppdu.py",
    "ingest/wire/snmpread.py",
    "ingest/wire/sysgate.py",
    "ingest/wire/usmcore.py",
    "proxy/__init__.py",
    "proxy/cli.py",
    "proxy/config.py",
    "proxy/credential.py",
    "proxy/diagnose.py",
    "proxy/forwarder.py",
    "proxy/link.py",
    "proxy/orders.py",
    "proxy/reads.py",
    "proxy/receiving.py",
    "proxy/report.py",
    "proxy/service.py",
)
#: What the appliance serves beside the zip, at ``/proxy/<name>``, and where each is in this folder.
#: The Linux installer sits beside the code, at the address its own first lines give (ADR #562).
PACKAGING = {
    "install.sh": "install_proxy.sh",
    "install.ps1": "packaging/install.ps1",
    "netcorenoc-proxy.service": "packaging/netcorenoc-proxy.service",
    "proxy.conf": "packaging/proxy.conf",
    "Dockerfile": "packaging/Dockerfile",
    "gnmic.yaml": "packaging/gnmic.yaml",  # ADR #607: not the proxy's; served beside it
}
_MAIN = b"import sys\nfrom netcorenoc.proxy.cli import main\nsys.exit(main())\n"
_EPOCH = (1980, 1, 1, 0, 0, 0)


@cache
def build() -> bytes:
    """``netcorenoc-proxy.pyz``: a shebang line, then a zip whose ``__main__.py`` starts the CLI."""
    root = resources.files("netcorenoc")
    out = io.BytesIO()
    out.write(b"#!/usr/bin/env python3\n")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        entries = [("__main__.py", _MAIN)]
        entries += [(f"netcorenoc/{m}", root.joinpath(m).read_bytes()) for m in MODULES]
        for name, data in sorted(entries):
            info = zipfile.ZipInfo(name, _EPOCH)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data)
    return out.getvalue()


def sha256() -> str:
    return hashlib.sha256(build()).hexdigest()


def packaging_file(name: str) -> bytes:
    """One of :data:`PACKAGING`, or ``KeyError``."""
    return resources.files("netcorenoc.proxy").joinpath(PACKAGING[name]).read_bytes()


def readme() -> bytes:
    """The proxy's guide: installing, verifying, troubleshooting (``README.md`` here)."""
    return resources.files("netcorenoc.proxy").joinpath("README.md").read_bytes()

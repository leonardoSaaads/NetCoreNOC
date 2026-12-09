"""The console's JavaScript and CSS, sent gzipped to a browser that accepts it (ADR #538).

**Only these two kinds, and never an API answer.** Compression and a secret in the same body are
what BREACH needs — an attacker who can put text into a compressed response beside a secret learns
the secret from the size. An `/api` answer can hold one beside what a person typed (a case's
feed, a customer's contacts, a token's prefix), so none is compressed: there is no compression
middleware, and this module is called by the static routes alone. The console's modules and
stylesheets hold no secret and no request's input: they are the same bytes for everyone.

**Compressed once, not per request.** Each file is gzipped at level 9 the first time it is asked
for and kept in memory — about 660 KiB for the whole console, from 1.8 MiB — so the CPU cost is paid
once per process, as a precompressed sibling on disk would pay it at build. There is no build step
(principle 6): what the browser decodes is the file on disk, byte for byte. `mtime=0` makes the
bytes, and so their validator, the same in every process.

Each representation has its own strong `ETag` (RFC 9110 §8.8.3: a different content coding is a
different representation), and both carry `Vary: Accept-Encoding`, so a cache in between keeps
them apart.
"""

from __future__ import annotations

import gzip
from functools import cache
from pathlib import Path

#: The media types sent gzipped. A JS module and a stylesheet compress to a third or less;
#: images, the font (WOFF2 is compressed already) and `index.html` go as they are.
COMPRESSIBLE = frozenset({"application/javascript", "text/css"})
VARY = {"Vary": "Accept-Encoding"}


def accepts_gzip(accept_encoding: str) -> bool:
    """Whether an `Accept-Encoding` header admits gzip (RFC 9110 §12.5.3).

    `gzip` (or its alias `x-gzip`) with a weight above zero, or `*` above zero when gzip is not
    named; `gzip;q=0` refuses it, whatever `*` says.
    """
    weights: dict[str, float] = {}
    for item in accept_encoding.lower().split(","):
        coding, _, params = item.strip().partition(";")
        if not coding:
            continue
        weight = 1.0
        name, _, value = params.strip().partition("=")
        if name.strip() == "q":
            try:
                weight = float(value)
            except ValueError:
                weight = 0.0
        weights[coding.strip()] = weight
    for coding in ("gzip", "x-gzip"):
        if coding in weights:
            return weights[coding] > 0
    return weights.get("*", 0.0) > 0


@cache
def gzipped(path: Path) -> bytes:
    """`path` gzipped at level 9, once per process; shipped files do not change while it runs."""
    return gzip.compress(path.read_bytes(), compresslevel=9, mtime=0)


def gzip_etag(identity_etag: str) -> str:
    """The gzip representation's validator, derived from the file's own (`"…"` → `"…-gzip"`)."""
    return identity_etag[:-1] + '-gzip"'


__all__ = ["COMPRESSIBLE", "VARY", "accepts_gzip", "gzip_etag", "gzipped"]

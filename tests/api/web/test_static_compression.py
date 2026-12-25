"""ADR #538: the console's JavaScript and CSS go gzipped; nothing else does, and no API answer.

The owner's rule, held here: compress the static modules and stylesheets — the same bytes for
everyone — and never a JSON answer, where a secret beside a person's text is what BREACH reads
back from the size.
"""

from __future__ import annotations

import gzip

import pytest

from netcorenoc.api.web.compress import COMPRESSIBLE, accepts_gzip, gzipped
from netcorenoc.api.web.static import STATIC_ASSETS, UI_DIR
from netcorenoc.store import Store

import authutil

GZIP = {"Accept-Encoding": "gzip, deflate"}
NONE = {"Accept-Encoding": "identity"}


Sent = tuple[int, dict[str, str], bytes]


async def _get(app: object, path: str, headers: dict[str, str]) -> Sent:
    """Status, headers and the body **as sent** (the client would otherwise decode it)."""
    async with (
        authutil.new_client(app) as client,
        client.stream("GET", path, headers=headers) as answer,
    ):
        raw = b"".join([chunk async for chunk in answer.aiter_raw()])
        return answer.status_code, dict(answer.headers), raw


@pytest.mark.parametrize(
    "asset", ["app.js", "app/views/noc/cases/cases.js", "styles/core/base.css"]
)
async def test_a_module_or_stylesheet_goes_gzipped_to_a_browser_that_accepts_it(
    store: Store, asset: str
) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    status, headers, raw = await _get(app, f"/{asset}", GZIP)
    assert status == 200
    assert headers["content-encoding"] == "gzip"
    assert headers["vary"] == "Accept-Encoding"
    assert headers["cache-control"] == "no-cache"
    assert gzip.decompress(raw) == (UI_DIR / asset).read_bytes(), "what decodes is the file"
    assert len(raw) < (UI_DIR / asset).stat().st_size * 0.6
    assert int(headers["content-length"]) == len(raw)


async def test_a_browser_that_refuses_gzip_gets_the_file_as_it_is(store: Store) -> None:
    _engine, _queue, app = await authutil.make_env(store)
    for refusal in (NONE, {"Accept-Encoding": "gzip;q=0, *;q=1"}, {"Accept-Encoding": "br"}):
        status, headers, raw = await _get(app, "/app/core/dom.js", refusal)
        assert status == 200
        assert "content-encoding" not in headers, refusal
        assert headers["vary"] == "Accept-Encoding", "a cache must still keep the two apart"
        assert raw == (UI_DIR / "app/core/dom.js").read_bytes()


async def test_each_representation_has_its_own_validator_and_revalidates(store: Store) -> None:
    """A different content coding is a different representation (RFC 9110 §8.8.3): one ETag each,
    and a 304 only for the representation the browser holds."""
    _engine, _queue, app = await authutil.make_env(store)
    _s, packed, _r = await _get(app, "/app/core/api.js", GZIP)
    _s, plain, _r = await _get(app, "/app/core/api.js", NONE)
    assert packed["etag"] != plain["etag"]
    assert packed["etag"].endswith('-gzip"')

    status, headers, raw = await _get(
        app, "/app/core/api.js", GZIP | {"If-None-Match": packed["etag"]}
    )
    assert (status, raw) == (304, b"")
    assert headers["vary"] == "Accept-Encoding" and headers["etag"] == packed["etag"]
    status, _h, _r = await _get(app, "/app/core/api.js", NONE | {"If-None-Match": packed["etag"]})
    assert status == 200, "the identity bytes are not what that validator named"


async def test_the_page_images_and_font_go_as_they_are(store: Store) -> None:
    """JS and CSS only, as asked: `index.html`, the SVGs and the font (WOFF2 is compressed) are
    sent unchanged and say nothing about varying."""
    _engine, _queue, app = await authutil.make_env(store)
    others = ["/", *(f"/{a}" for a, kind in STATIC_ASSETS.items() if kind not in COMPRESSIBLE)]
    for path in others:
        status, headers, _raw = await _get(app, path, GZIP)
        assert status == 200, path
        assert "content-encoding" not in headers, path
        assert "vary" not in headers, path


async def test_no_api_answer_is_ever_compressed(store: Store) -> None:
    """BREACH: no compression middleware, and a JSON answer — signed in or not, large or small —
    goes as it is to a client that asks for gzip."""
    _engine, _queue, app = await authutil.make_env(store)
    names = {m.cls.__name__ for m in app.user_middleware}  # type: ignore[attr-defined]
    assert not {n for n in names if "zip" in n.lower() or "compress" in n.lower()}, names
    for path in ("/healthz", "/api/me", "/api/situations"):
        _status, headers, _raw = await _get(app, path, GZIP)
        assert "content-encoding" not in headers, path
    client = await authutil.client_as(app, "admin")
    try:
        for path in ("/api/me", "/api/situations?limit=200", "/api/openapi.json"):
            answer = await client.get(path, headers=GZIP)
            assert answer.status_code == 200, path
            assert "content-encoding" not in answer.headers, path
    finally:
        await client.aclose()


@pytest.mark.parametrize(
    ("header", "gzip_ok"),
    [
        ("gzip", True),
        ("gzip, deflate, br, zstd", True),
        ("x-gzip", True),
        ("GZIP;q=0.5", True),
        ("*", True),
        ("br;q=1, *;q=0.1", True),
        ("", False),
        ("identity", False),
        ("br, zstd", False),
        ("gzip;q=0", False),
        ("gzip;q=0, *", False),
        ("*;q=0", False),
        ("gzip;q=nonsense", False),
    ],
)
def test_accept_encoding_is_read_with_its_weights(header: str, gzip_ok: bool) -> None:
    assert accepts_gzip(header) is gzip_ok


def test_the_compressed_bytes_are_the_same_in_every_process() -> None:
    """`mtime=0`: no timestamp in the gzip header, so the bytes — and the validator a browser
    holds — do not change when the appliance restarts."""
    path = UI_DIR / "app/core/format.js"
    assert gzipped(path) == gzip.compress(path.read_bytes(), compresslevel=9, mtime=0)
    assert gzipped(path)[4:8] == b"\x00\x00\x00\x00"

# 538. The console's JavaScript and CSS travel gzipped, its modules are preloaded, and no API answer is compressed

Release: v0.31.0

- **Context**: the owner deferred gzip and `modulepreload` from #537's round to this one: compress
  the static JavaScript and CSS only, never the API's JSON. The console is 176 ES modules and 32
  stylesheets with no build step (principle 6), every one `no-cache` with a content ETag (v0.23.0).
  Measured in Chromium against the compose lab: a load is 224 requests and **2 040 KiB**; every
  module is imported statically from `app.js`, **seven levels deep**, so the browser learns the
  graph one level per round trip; and over 40 ms and 20 Mbit/s a cold load took **~1 940 ms** and a
  reload — 209 revalidations, each a 304 — ~1 700 ms.
- **Decision**:
  1. **gzip for `application/javascript` and `text/css` only** (`api/web/compress.py`), chosen in
     the static route by the request's `Accept-Encoding` (weights read as RFC 9110 §12.5.3 says;
     `gzip;q=0` refuses). Each file is compressed once per process at level 9 with `mtime=0` and
     kept in memory (~660 KiB) — a precompressed sibling's cost without a build step or a second
     file on disk; what the browser decodes is the file, byte for byte.
  2. **One validator per representation**: the gzip body's ETag is the file's with `-gzip`, and
     both carry `Vary: Accept-Encoding`, so a 304 is only ever for the bytes the browser holds and
     a cache in between keeps the two apart.
  3. **Nothing else is compressed.** `index.html`, the SVGs and the WOFF2 font (compressed already)
     go as they are; there is **no compression middleware**, so no `/api` answer, signed in or
     not, is ever compressed: a secret beside a person's text in one compressed body is what BREACH
     reads back from its size. `docs/security.md` asks the same of a reverse proxy in front.
  4. **`<link rel="modulepreload">` for the whole graph** in `index.html`, breadth first after the
     stylesheets: all 175 modules are asked for while the head is read, not one level at a time.
     A hand-written list goes stale, so `tests/ui/test_modulepreload.py` reads the graph from the
     sources and holds the list to it exactly and in order, and fails if a module ever imports
     with `import()`, which the walk could not see. No `Link` header: 175 entries would pass the
     8 KiB header limit of common proxies.
- **Measured after** (same lab, same link, mean of three):

  | | before | after |
  |---|---|---|
  | Bytes per cold load | 2 040 KiB | **870 KiB** (−57 %) |
  | Cold load, HTTP/1.1, local | ~580 ms | ~375 ms |
  | Cold load, HTTP/1.1, 40 ms | ~1 940 ms | ~1 745 ms (gzip alone ~1 765) |
  | Reload, HTTP/1.1, 40 ms | ~1 700 ms | ~1 665 ms |
  | Cold load, HTTP/2 proxy, 40 ms, without / with the preload list | ~805 ms | **~575 ms** (−29 %) |

  Over HTTP/1.1 (uvicorn, built-in TLS included) the six connections a browser opens per origin
  bound the gain: 224 requests take ~37 rounds whatever their order, so gzip gives most of it and
  the preload list little. Behind a proxy that speaks HTTP/2 the requests share one connection and
  the list removes the seven-level waterfall.
- **Not done**: Brotli, which would need a runtime dependency; zstd, in the standard library only
  from Python 3.14 (the image's, not the oldest supported) and not decoded by every browser; and
  versioned, `immutable` module URLs, which would end the 209 revalidations of a reload but need
  `index.html` rewritten per release — a transformation principle 6 rules out, and the owner's to
  weigh.
- **Consequences**: `tests/api/web/test_static_compression.py` (gzip for JS and CSS, identity on
  refusal, validators, `Vary`, nothing else compressed, no API answer compressed, the header's
  weights, stable bytes) and `tests/ui/test_modulepreload.py`; `index.html` grows from 3 414 to
  14 909 bytes; the src and console pins move.

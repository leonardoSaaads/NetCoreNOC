"""The proxy, downloadable from the appliance it forwards to: `/proxy/<file>` (ADR #512).

A customer's host fetches the proxy from the server it will talk to — the one file
``netcorenoc-proxy.pyz`` built from this appliance's own code (so the two always agree), its
installers, its service unit, its sample configuration, its guide, and ``SHA256SUMS`` to verify
them. As Zabbix publishes its proxy packages, these are **public**: they are code and documents,
no secret is in any of them (the token is pasted on the customer's host, never downloaded), and a
host about to be installed has no session to sign in with. Every one is served under the same
security headers as the console, with a content hash for an ETag.
"""

from __future__ import annotations

import hashlib
from functools import cache

from fastapi import FastAPI, Request, Response

from netcorenoc.api.core.context import AppContext
from netcorenoc.api.core.declare import DeclaredRoutes
from netcorenoc.proxy import package

__all__ = ["DOWNLOADS", "register"]

_TEXT = "text/plain; charset=utf-8"
#: What is served at ``/proxy/<name>``, and as what. `public_paths.py` lists each path.
DOWNLOADS: dict[str, str] = {
    "netcorenoc-proxy.pyz": "application/octet-stream",
    "SHA256SUMS": _TEXT,
    "README.md": _TEXT,  # read in the browser tab the console opens, not downloaded
    **dict.fromkeys(package.PACKAGING, _TEXT),
}


def body(name: str) -> bytes:
    """A download's bytes. Code and documents only: nothing here is per appliance or secret."""
    if name == "netcorenoc-proxy.pyz":
        return package.build()
    if name == "SHA256SUMS":
        return sums()
    if name == "README.md":
        return package.readme()
    return package.packaging_file(name)


@cache
def sums() -> bytes:
    """``sha256sum``'s format: what `install.sh` and `install.ps1` verify the download against."""
    names = [n for n in DOWNLOADS if n != "SHA256SUMS"]
    lines = [f"{hashlib.sha256(body(n)).hexdigest()}  {n}" for n in sorted(names)]
    return ("\n".join(lines) + "\n").encode("ascii")


def register(app: FastAPI, ctx: AppContext) -> None:
    """Register the proxy's downloads on `app`."""
    del ctx  # nothing here reads the appliance's state
    route = DeclaredRoutes(app)

    def _serve(name: str, media_type: str) -> None:
        async def serve(request: Request) -> Response:
            data = body(name)
            tag = '"' + hashlib.sha256(data).hexdigest()[:32] + '"'
            headers = {"Cache-Control": "no-cache", "ETag": tag}
            if name.endswith(".pyz"):
                headers["Content-Disposition"] = f'attachment; filename="{name}"'
            if request.headers.get("if-none-match") == tag:
                return Response(status_code=304, headers=headers)
            return Response(data, media_type=media_type, headers=headers)

        route.get(f"/proxy/{name}", include_in_schema=False)(serve)

    for _name, _media in DOWNLOADS.items():
        _serve(_name, _media)

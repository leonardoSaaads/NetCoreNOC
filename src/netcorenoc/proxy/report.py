"""`netcorenoc-proxy report`: one page a customer sends to the NOC, with no secret in it (ADR #527).

What the NOC asks first when a customer says *"traps do not arrive"* — which version, which
settings, is it running, what does the test say, what did the log say last — in one text a person
can paste into an e-mail or a ticket::

    sudo netcorenoc-proxy report > proxy-report.txt

**The token never appears in it**: the configuration is printed from the parsed settings, key by key
(the token file's *path*, never its content), and every line — the log included — passes through
`redact`, which hides anything shaped like a proxy token and the token itself.

Also where `netcorenoc-proxy status` gets its rows, so the two say the same thing the same way.
"""

from __future__ import annotations

import os
import platform
import re
import socket
import sys
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from netcorenoc.proxy import diagnose
from netcorenoc.proxy.config import ConfigError, ProxyConfig
from netcorenoc.proxy.credential import TokenError

__all__ = ["ago", "build", "redact", "status_rows", "tail"]

_TOKEN = re.compile(r"ncp_[A-Za-z0-9_\-]+")
#: How much of the end of the log is read: enough for the last lines, bounded for a huge file.
_TAIL_BYTES = 64 * 1024


def redact(text: str, exact: str | None = None) -> str:
    """`text` with the token (`exact`), and anything shaped like a proxy token, hidden."""
    if exact:
        text = text.replace(exact, "ncp_…(hidden)")
    return _TOKEN.sub("ncp_…(hidden)", text)


def ago(ts: object) -> str:
    if not isinstance(ts, (int, float)) or not ts:
        return "never"
    seconds = max(0, int(time.time() - ts))
    for size, unit in ((86400, "d"), (3600, "h"), (60, "min")):
        if seconds >= size:
            return f"{seconds // size} {unit} ago"
    return f"{seconds} s ago"


def status_rows(status: dict[str, Any], version: str) -> tuple[bool, list[tuple[str, str]]]:
    """Whether the proxy is running, and what `status` prints about it, row by row."""
    fresh = time.time() - float(status.get("written_at", 0)) < diagnose.STALE_S
    used = int(status.get("buffer_bytes", 0)) / 1024 / 1024
    most = int(status.get("buffer_max_bytes", 1)) / 1024 / 1024
    error = status.get("last_error")
    rows = [
        (
            "state",
            f"running (pid {status.get('pid')})"
            if fresh
            else "NOT RUNNING — last seen " + ago(status.get("written_at")),
        ),
        ("server", str(status.get("server"))),
        ("listening", f"UDP {status.get('listen')}"),
        (
            "received",
            f"{status.get('received', 0)} trap(s) since it started, "
            + ago(status.get("started_at")),
        ),
        ("sources", ", ".join(status.get("sources") or []) or "none yet"),
        (
            "forwarded",
            f"{status.get('forwarded', 0)} · the server last answered "
            + ago(status.get("last_ok_at")),
        ),
        ("waiting", f"{status.get('backlog', 0)} trap(s) on disk ({used:.1f} of {most:.0f} MB)"),
        (
            "dropped",
            f"{status.get('dropped', 0)} (buffer full) · refused sources {status.get('denied', 0)}",
        ),
        ("last error", _last_error(status) if error else "none"),
        ("version", str(status.get("version") or version)),
    ]
    return fresh, rows


def _last_error(status: dict[str, Any]) -> str:
    text = f"{status.get('last_error')} ({ago(status.get('last_error_at'))})"
    if (status.get("last_ok_at") or 0) > (status.get("last_error_at") or 0):
        text += " — recovered: the server has answered since"
    return text


def tail(path: Path, lines: int = 40) -> list[str]:
    """The last `lines` lines of a log file, read from its end only."""
    try:
        with path.open("rb") as handle:
            size = handle.seek(0, os.SEEK_END)
            handle.seek(max(0, size - _TAIL_BYTES))
            data = handle.read()
    except OSError:
        return []
    return data.decode("utf-8", "replace").splitlines()[-lines:]


def _settings(config: ProxyConfig) -> list[str]:
    token = (
        "from NETCORENOC_PROXY_TOKEN"
        if config.token
        else f"from {config.token_file} (content not shown)"
    )
    return [
        f"source          {config.source or 'command line / environment'}",
        f"server          {config.server}",
        f"token           {token}",
        f"listen          {config.host}:{config.port}",
        f"allowed_sources {config.allowlist or '(every source)'}",
        f"spool_dir       {config.spool_dir} (max {config.max_bytes // 1024 // 1024} MB)",
        f"ca_file         {config.ca_file or '(the system CAs)'}",
        f"log_file        {config.log_file or '(standard error / journald)'} · {config.log_level}",
        f"status_file     {config.status_file}",
    ]


def build(
    load: Callable[[], ProxyConfig],
    version: str,
    run_checks: Callable[[], Iterable[diagnose.Check]],
) -> str:
    """The whole report, redacted."""
    contained = Path("/.dockerenv").exists() or Path("/run/.containerenv").exists()
    out = [
        "NetCoreNOC proxy — support report (the token is never included)",
        f"generated  {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} "
        f"on {socket.gethostname()}",
        f"version    netcorenoc-proxy {version} · Python {sys.version.split()[0]} · "
        f"{platform.system()} {platform.release()} {platform.machine()}"
        + (" · in a container" if contained else ""),
        "",
        "== configuration",
    ]
    exact: str | None = None
    config: ProxyConfig | None = None
    try:
        config = load()
        out += _settings(config)
        exact = config.credential()
    except TokenError as exc:
        out.append(f"                {exc}")
    except ConfigError as exc:
        out.append(f"cannot be read: {exc}")
    out += ["", "== test"]
    results = list(run_checks())
    out += [diagnose.render(results), "", diagnose.verdict(results)]
    if config is not None:
        out += ["", "== status"]
        status = diagnose.read_status(config.status_file)
        if status is None:
            out.append(f"no status in {config.status_file}: the proxy has not run on this host")
        else:
            out += [f"{label:>11}  {value}" for label, value in status_rows(status, version)[1]]
        if config.log_file:
            out += ["", f"== log (last lines of {config.log_file})"]
            out += tail(Path(config.log_file)) or ["(empty, or not readable by this user)"]
        else:
            out += ["", "== log", "on standard error: journalctl -u netcorenoc-proxy -n 50"]
    return redact("\n".join(out), exact) + "\n"

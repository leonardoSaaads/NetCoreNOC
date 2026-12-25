"""`netcorenoc-proxy`: run the proxy, test every step to the server, show its status (ADR #512).

::

    netcorenoc-proxy run      receive traps and forward them (what the service runs)
    netcorenoc-proxy test     check configuration, DNS, firewall, TLS, token, listener, buffer
    netcorenoc-proxy token    paste the broker's token (or a new one): used at once
    netcorenoc-proxy status   what the running proxy received, forwarded and keeps on disk
    netcorenoc-proxy report   all of the above on one page for the NOC, without the token
    netcorenoc-proxy version

Every command reads the same configuration (``--config``, else the platform's default); flags
override it. ``python -m netcorenoc proxy`` on the appliance's own host runs the same code.
"""

from __future__ import annotations

import argparse
import getpass
import json
import logging
import logging.handlers
import os
import sys
from dataclasses import replace
from pathlib import Path

from netcorenoc import __version__
from netcorenoc.proxy import diagnose, report
from netcorenoc.proxy.config import (
    DEFAULT_CONFIG,
    ConfigError,
    ProxyConfig,
    load,
    run_as,
)
from netcorenoc.proxy.credential import TokenError, save_token
from netcorenoc.proxy.service import drop_privileges, run

__all__ = ["main"]

_FLAGS = {
    "server": "the appliance, https://noc.example.com",
    "token_file": "the file holding the broker's token (else NETCORENOC_PROXY_TOKEN)",  # nosec B105
    "listen": "UDP address:port the devices send their traps to (0.0.0.0:162)",
    "spool_dir": "the buffer's directory: traps wait there while the link is down",
    "spool_max_mb": "the buffer's maximum size in MB (1024)",
    "ca_file": "a CA bundle that signs the server's certificate",
    "http_proxy": "an HTTP proxy to reach the server through, http://host:port (default: none)",
    "allowed_sources": "sources accepted, as CIDRs (default: every source)",
    "log_file": "write the log here, rotated (default: standard error / journald)",
    "log_level": "debug, info, warning or error",
}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="netcorenoc-proxy",
        description="NetCoreNOC proxy: receives a network's SNMP traps and forwards them to the "
        "NetCoreNOC appliance over HTTPS, keeping them on disk while the link is down.",
    )
    parser.add_argument(
        "--config", type=Path, help=f"configuration file (default {DEFAULT_CONFIG})"
    )
    for key, text in _FLAGS.items():
        parser.add_argument("--" + key.replace("_", "-"), dest=key, help=text)
    # The flags `python -m netcorenoc proxy` had before ADR #512, still accepted.
    parser.add_argument("--spool", dest="spool_dir", help=argparse.SUPPRESS)
    parser.add_argument("--max-spool-mb", dest="spool_max_mb", help=argparse.SUPPRESS)
    parser.add_argument("--allowlist", dest="allowed_sources", help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("run", help="receive and forward (what the service runs)")
    test = sub.add_parser("test", help="check every step between this host and the server")
    test.add_argument("--probe", help="the test identifier to send (default: a random one)")
    sub.add_parser("token", help="paste the broker's token, or a new one (nothing to restart)")
    status = sub.add_parser("status", help="what the running proxy received and forwarded")
    status.add_argument("--json", action="store_true", help="the raw status, as JSON")
    report_cmd = sub.add_parser(
        "report", help="a support report to send to the NOC (never contains the token)"
    )
    report_cmd.add_argument("--probe", help=argparse.SUPPRESS)
    sub.add_parser("version", help="print the version")
    return parser


def _load(args: argparse.Namespace) -> ProxyConfig:
    """The configuration file, then ``NETCORENOC_PROXY_SERVER`` (a container's), then the flags."""
    overrides = {key: str(getattr(args, key) or "") for key in _FLAGS}
    overrides["server"] = overrides["server"] or os.environ.get("NETCORENOC_PROXY_SERVER", "")
    path = args.config
    if path is None and (DEFAULT_CONFIG.exists() or not overrides["server"]):
        path = DEFAULT_CONFIG
    return replace(load(path, overrides), version=__version__)


def _logging(config: ProxyConfig) -> None:
    handler: logging.Handler
    if config.log_file:
        Path(config.log_file).parent.mkdir(parents=True, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(
            config.log_file,
            maxBytes=config.log_size_mb * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
    else:
        handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(config.log_level.upper())


def _status(config: ProxyConfig, as_json: bool) -> int:
    status = diagnose.read_status(config.status_file)
    if status is None:
        print(f"no status in {config.status_file}: the proxy has not run on this host yet")
        return 1
    if as_json:
        print(json.dumps(status, indent=2))
        return 0
    fresh, rows = report.status_rows(status, __version__)
    for label, value in rows:
        print(f"{label:>11}  {value}")
    return 0 if fresh else 1


def _token(config: ProxyConfig) -> int:
    """Keep the token typed (not shown) or piped in. The running proxy uses it within a second."""
    typed = sys.stdin.isatty()
    text = getpass.getpass("The broker's token (ncp_…, not shown): ") if typed else sys.stdin.read()
    try:
        save_token(config.token_file, text, config.spool_dir.parent)
    except (TokenError, OSError) as exc:
        print(f"netcorenoc-proxy: {exc}", file=sys.stderr)
        return 2
    print(f"saved in {config.token_file}: the proxy uses it now — netcorenoc-proxy test checks it")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    command = args.command or "run"
    if command == "version":
        print(f"netcorenoc-proxy {__version__} (Python {sys.version.split()[0]})")
        return 0
    if command != "run":  # which binds the trap port first, as root in a container (ADR #562)
        try:
            drop_privileges(run_as())
        except ConfigError as exc:
            print(f"netcorenoc-proxy: {exc}", file=sys.stderr)
            return 2
    if command == "test":
        print(f"NetCoreNOC proxy {__version__} — testing the path to the server\n")
        results = list(diagnose.checks(lambda: _load(args), probe_id=args.probe))
        print(diagnose.render(results))
        print("\n" + diagnose.verdict(results))
        return 1 if any(r.state == "fail" for r in results) else 0
    if command == "report":
        text = report.build(
            lambda: _load(args),
            __version__,
            lambda: diagnose.checks(lambda: _load(args), probe_id=args.probe),
        )
        sys.stdout.write(text)
        return 0
    try:
        config = _load(args)
    except ConfigError as exc:
        print(f"netcorenoc-proxy: {exc}", file=sys.stderr)
        return 2
    if command == "status":
        return _status(config, args.json)
    if command == "token":
        return _token(config)
    _logging(config)
    return run(config)


if __name__ == "__main__":
    raise SystemExit(main())

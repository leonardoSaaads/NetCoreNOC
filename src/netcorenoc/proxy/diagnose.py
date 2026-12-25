"""`netcorenoc-proxy test`: every step between a device and the server, checked in order (ADR #512).

What an administrator asks when traps do not arrive — *is it the firewall? the certificate? the
token? is the proxy even running?* — answered one line each, in the order a packet travels, and
each failure with what to do about it::

    [ OK ] configuration    /etc/netcorenoc-proxy/proxy.conf
    [ OK ] DNS              noc.example.com → 203.0.113.10
    [ OK ] TCP              203.0.113.10:443 answers (23 ms)
    [ OK ] TLS              certificate valid for noc.example.com until 2027-03-01
    [FAIL] token            HTTP 401: the token was refused …
           → issue a new token on the broker's page, then run: netcorenoc-proxy token

The probe that reaches the server carries an identifier the broker's page shows ("last test …"),
so the person at the console sees the same test arrive. Nothing here sends a trap.
"""

from __future__ import annotations

import ipaddress
import json
import secrets
import socket
import ssl
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from netcorenoc.proxy.config import ConfigError, ProxyConfig
from netcorenoc.proxy.credential import TokenError
from netcorenoc.proxy.forwarder import PROBE_MAGIC
from netcorenoc.proxy.link import Link, probe_body

__all__ = ["Check", "checks", "read_status", "render", "verdict"]

#: A status file older than this means the service is not running (it rewrites it every 5 s).
STALE_S = 30.0


@dataclass(frozen=True)
class Check:
    state: str  # "ok", "warn", "fail", "skip"
    step: str
    detail: str
    fix: str = ""


def read_status(path: Path) -> dict[str, Any] | None:
    try:
        return dict(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


def _literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _dns(host: str, port: int) -> tuple[Check, list[tuple[Any, ...]]]:
    if _literal(host):  # `server` names an IPv4 or IPv6 address: nothing to look up
        try:
            found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            return Check(
                "fail",
                "DNS",
                f"{host}: this host cannot use that address family ({exc.strerror})",
                "an IPv6 server needs IPv6 on this host — or name the server by its IPv4 address",
            ), []
        return Check("skip", "DNS", f"{host} is an address — nothing to resolve"), found
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        return Check(
            "fail",
            "DNS",
            f"{host} does not resolve ({exc.strerror})",
            "check the server's name, or this host's DNS servers (/etc/resolv.conf)",
        ), []
    addresses = sorted({str(a[4][0]) for a in found})
    return Check("ok", "DNS", f"{host} → {', '.join(addresses[:3])}"), found


#: What each way a connection fails says, and what to do about it. A refusal is an answer — the
#: host is reached and nothing listens there (or a firewall rejects); silence is a drop on the way.
_TCP_ADVICE = {
    "refused": "the server's host answered but nothing listens on TCP {port}: check the port in "
    "`server` (the appliance's HTTPS port) and that the appliance is running — or a firewall "
    "on the way rejects it",
    "timeout": "nothing answered within 5 s: a firewall or ACL between this host and the server "
    "drops TCP {port} — allow this host to reach the server on {port} (outbound), or, if your "
    "network requires an HTTP proxy, set http_proxy = http://host:port",
    "unreachable": "this host has no route to the server: check its default gateway and the "
    "routes towards the appliance's network",
}


def _tcp_kind(exc: OSError) -> str:
    if isinstance(exc, ConnectionRefusedError):
        return "refused"
    if isinstance(exc, TimeoutError):
        return "timeout"
    return "unreachable"


def _tcp(found: list[tuple[Any, ...]], port: int) -> Check:
    errors, kinds = [], []
    for family, kind, proto, _name, address in found:
        start = time.monotonic()
        try:
            with socket.socket(family, kind, proto) as sock:
                sock.settimeout(5)
                sock.connect(address)
            ms = (time.monotonic() - start) * 1000
            return Check("ok", "TCP", f"{address[0]}:{port} answers ({ms:.0f} ms)")
        except OSError as exc:
            kinds.append(_tcp_kind(exc))
            errors.append(f"{address[0]}: {exc.strerror or 'timed out'}")
    advice = _TCP_ADVICE[kinds[0] if kinds else "unreachable"].format(port=port)
    return Check("fail", "TCP", f"port {port} unreachable — " + "; ".join(errors), advice)


def _tls(host: str, port: int, ca_file: str | None) -> Check:
    context = ssl.create_default_context(cafile=ca_file)
    try:
        with (
            socket.create_connection((host, port), timeout=10) as raw,
            context.wrap_socket(raw, server_hostname=host) as tls,
        ):
            cert = tls.getpeercert() or {}
            version = tls.version()
    except ssl.SSLCertVerificationError as exc:
        message = str(exc.verify_message)
        if "mismatch" in message:  # trusted, but issued for another name or address
            fix = (
                f"the certificate does not name {host}: set server = to the name the certificate "
                "carries, or give the appliance a certificate whose subjectAltName includes "
                + (f"IP:{host}" if _literal(host) else f"DNS:{host}")
            )
        else:
            fix = (
                "give the proxy the CA that signed it (ca_file = /path/ca.pem), or use a "
                "certificate from a public CA on the appliance"
            )
        return Check("fail", "TLS", f"the server's certificate is not trusted: {message}", fix)
    except (ssl.SSLError, OSError) as exc:
        return Check(
            "fail",
            "TLS",
            f"no TLS session: {exc}",
            "something on the path answers without TLS — a captive proxy or the wrong port",
        )
    until = str(cert.get("notAfter", "")) or "an unknown date"
    return Check("ok", "TLS", f"{version}, certificate valid for {host} until {until}")


def _token(config: ProxyConfig, probe_id: str) -> Check:
    report = {"backlog": 0, "dropped": 0, "host": socket.gethostname()[:64]}
    body = probe_body("test-" + secrets.token_hex(8), config.version, probe_id, report)
    try:
        status, answer = Link(config).post(body)
    except TokenError as exc:
        fix = "issue one on the broker's page (New token), then run: netcorenoc-proxy token"
        return Check("fail", "token", str(exc).partition(" — ")[0], fix)
    except ConnectionError as exc:
        plain = config.server.startswith("http://")
        return Check(
            "fail",
            "token",
            f"no answer: {exc}",
            "it may serve https:// now: name it that way"
            if plain
            else "see the TCP and TLS lines above",
        )
    if status == 200:
        return Check("ok", "token", f"accepted — the broker's page shows test {probe_id}")
    fixes = {
        401: "issue a new token on the broker's page (Administer → New token), then run: "
        "netcorenoc-proxy token (nothing to restart)",
        403: "switch the broker on in NetCoreNOC",
        404: "the server is not NetCoreNOC, or is older than brokers: check the server URL",
        429: "wait a minute: this address sent too many requests",
    }
    return Check(
        "fail",
        "token",
        f"HTTP {status}: {answer.get('detail', '')}".strip(),
        fixes.get(status, "see the server's answer above"),
    )


def _service(config: ProxyConfig) -> Iterator[Check]:
    status = read_status(config.status_file)
    age = time.time() - float(status.get("written_at", 0)) if status else None
    if status is None or age is None or age > STALE_S:
        yield Check(
            "fail",
            "service",
            f"the proxy is not running (no fresh status in {config.status_file})",
            "start it: systemctl enable --now netcorenoc-proxy (Linux) or "
            "Start-ScheduledTask 'NetCoreNOC Proxy' (Windows); its log says why it stopped",
        )
        return
    yield Check(
        "ok",
        "service",
        f"running (pid {status['pid']}), listening on UDP "
        f"{status['listen']}, {status['received']} trap(s) received",
    )
    # The listener itself: the address it is bound to, or this host's loopback for a wildcard.
    wildcard = {"0.0.0.0": "127.0.0.1", "::": "::1"}  # nosec B104 - addresses compared, not bound
    target = wildcard.get(config.host, config.host)
    before = int(status.get("probes", 0))
    try:
        with socket.socket(
            socket.AF_INET6 if ":" in target else socket.AF_INET, socket.SOCK_DGRAM
        ) as sock:
            sock.sendto(PROBE_MAGIC + secrets.token_hex(4).encode(), (target, config.port))
    except OSError as exc:
        yield Check("fail", "listener", f"cannot send to UDP {config.port}: {exc}")
        return
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        time.sleep(1)
        now = read_status(config.status_file) or {}
        # A proxy restarted a moment ago counts from zero, whatever the one before it had seen.
        if int(now.get("probes", 0)) > (before if now.get("pid") == status["pid"] else 0):
            yield Check("ok", "listener", f"a test datagram to UDP {config.port} was received")
            break
    else:
        yield Check(
            "warn",
            "listener",
            f"a test datagram to UDP {config.port} was not seen in 8 s",
            "the proxy listens on another address (listen =), or a local firewall drops UDP",
        )
    if status.get("last_error") and (status.get("last_error_at") or 0) > (
        status.get("last_ok_at") or 0
    ):
        yield Check(
            "warn",
            "link",
            f"its last attempt failed: {status['last_error']}",
            "the lines above say where; it retries by itself and loses nothing",
        )
    yield from _sources(status)
    yield from _buffer(status)


def _gateway() -> str | None:
    """This host's default gateway (Linux), or None."""
    try:
        lines = Path("/proc/net/route").read_text(encoding="ascii").splitlines()[1:]
    except OSError:
        return None
    for line in lines:
        fields = line.split()
        if len(fields) > 2 and fields[1] == "00000000":
            return str(ipaddress.IPv4Address(bytes.fromhex(fields[2])[::-1]))
    return None


def _sources(status: dict[str, Any]) -> Iterator[Check]:
    """Who sent the latest traps — and whether a NAT in front of a container made them one."""
    sources = [str(s) for s in status.get("sources") or []]
    if not sources:
        return
    contained = Path("/.dockerenv").exists() or Path("/run/.containerenv").exists()
    gateway = _gateway() if contained else None
    if gateway and set(sources) == {gateway}:
        yield Check(
            "warn",
            "sources",
            f"every trap seems to come from {gateway}, this container's gateway",
            "the port mapping rewrites the devices' addresses, and the appliance would see one "
            "device: run the container with --network host (see the guide)",
        )
        return
    yield Check("ok", "sources", "latest from " + ", ".join(sources[-3:]))


def _buffer(status: dict[str, Any]) -> Iterator[Check]:
    backlog, dropped = int(status.get("backlog", 0)), int(status.get("dropped", 0))
    used = int(status.get("buffer_bytes", 0)) / 1024 / 1024
    most = int(status.get("buffer_max_bytes", 1)) / 1024 / 1024
    if dropped:
        yield Check(
            "fail",
            "buffer",
            f"{dropped} trap(s) dropped: the buffer was full ({used:.0f} of {most:.0f} MB)",
            "raise spool_max_mb, or restore the link sooner",
        )
    elif backlog:
        yield Check(
            "warn",
            "buffer",
            f"{backlog} trap(s) wait on disk ({used:.1f} of {most:.0f} "
            "MB) — they are sent as soon as the server answers",
        )
    else:
        yield Check(
            "ok", "buffer", f"empty — everything received was delivered ({most:.0f} MB available)"
        )


def checks(load: Callable[[], ProxyConfig], *, probe_id: str | None = None) -> Iterator[Check]:
    """Run the checks in the order a trap travels; stop at the first one the rest depend on."""
    try:
        config = load()
    except ConfigError as exc:
        yield Check("fail", "configuration", str(exc), "correct the setting it names")
        return
    yield Check("ok", "configuration", config.source or "from the command line")
    parts = urlsplit(config.server)
    host = parts.hostname or ""
    port = parts.port or (443 if parts.scheme == "https" else 80)
    via = urlsplit(config.http_proxy) if config.http_proxy else None
    # Through an HTTP proxy, the first hop is the proxy: it resolves and reaches the server.
    first, first_port = (via.hostname or "", via.port or 3128) if via else (host, port)
    found_check, found = _dns(first, first_port)
    yield found_check
    if not found:
        return
    tcp = _tcp(found, first_port)
    yield tcp if via is None else replace(tcp, step="HTTP proxy")
    if tcp.state != "ok":
        return
    if via is not None:
        yield Check(
            "skip", "TLS", f"through {config.http_proxy}: the token step proves it end to end"
        )
    elif parts.scheme == "https":
        tls = _tls(host, port, config.ca_file)
        yield tls
        if tls.state != "ok":
            return
    else:
        yield Check("skip", "TLS", "http:// to a server on this host — nothing to encrypt")
    token = _token(config, probe_id or secrets.token_hex(3))
    yield token
    yield from _service(config)


SYMBOL = {"ok": "[ OK ]", "warn": "[WARN]", "fail": "[FAIL]", "skip": "[SKIP]"}


def verdict(results: list[Check]) -> str:
    """One sentence for whoever is on the phone with the NOC: where the path breaks, or that it
    does not."""
    failed = next((r for r in results if r.state == "fail"), None)
    if failed is not None:
        return f"RESULT: blocked at {failed.step} — {failed.fix or failed.detail}"
    warned = [r.step for r in results if r.state == "warn"]
    if warned:
        return "RESULT: traps reach NetCoreNOC, with warnings on: " + ", ".join(warned)
    return "RESULT: traps from this host reach NetCoreNOC."


def render(results: list[Check]) -> str:
    lines = []
    for check in results:
        lines.append(f"{SYMBOL[check.state]} {check.step:<13} {check.detail}")
        if check.fix:
            lines.append(f"{'':>21}→ {check.fix}")
    return "\n".join(lines)

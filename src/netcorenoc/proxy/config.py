"""The proxy's configuration: one INI file, as `zabbix_proxy.conf` is (ADR #512).

Read from ``/etc/netcorenoc-proxy/proxy.conf`` on Linux and from
``%ProgramData%\\NetCoreNOC Proxy\\proxy.conf`` on Windows, or the file ``--config`` names. Every
key has a default except the server; the token lives in its own file, readable by the proxy's user
alone, so the configuration can be shown, copied and versioned without a secret in it::

    [proxy]
    server = https://noc.example.com
    token_file = /etc/netcorenoc-proxy/proxy.token
    listen = 0.0.0.0:162

Command-line flags override the file (``--server``, ``--listen`` …), and ``NETCORENOC_PROXY_TOKEN``
overrides the token file — for a container, where a secret arrives as an environment variable.
"""

from __future__ import annotations

import configparser
import ipaddress
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

__all__ = [
    "DEFAULT_CONFIG",
    "ConfigError",
    "Network",
    "ProxyConfig",
    "allowed",
    "check_server",
    "load",
    "normalize_server",
    "parse_allowlist",
    "parse_listen",
    "plain_source",
]

Network = ipaddress.IPv4Network | ipaddress.IPv6Network


def _default_root() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "NetCoreNOC Proxy"
    return Path("/etc/netcorenoc-proxy")


#: Where the configuration is looked for when ``--config`` names none.
DEFAULT_CONFIG = _default_root() / "proxy.conf"
_DATA = (
    Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "NetCoreNOC Proxy"
    if sys.platform == "win32"
    else Path("/var/lib/netcorenoc-proxy")
)
LOG_LEVELS = ("debug", "info", "warning", "error")


class ConfigError(ValueError):
    """A configuration the proxy cannot start with, in a sentence that says what to change."""


@dataclass(frozen=True)
class ProxyConfig:
    server: str
    token: str
    spool_dir: Path = _DATA / "spool"
    host: str = "0.0.0.0"  # nosec B104 - a trap receiver listens on the network it serves
    port: int = 162
    max_bytes: int = 1024 * 1024 * 1024
    ca_file: str | None = None
    #: An HTTP proxy the network requires for HTTPS (CONNECT), or empty: connect directly. Never
    #: taken from the environment, so `test` checks the path the batches really take.
    http_proxy: str = ""
    allowlist: str = ""
    version: str = ""
    #: Empty: to standard error (journald on Linux keeps it). Else a file rotated at `log_size_mb`.
    log_file: str = ""
    log_level: str = "info"
    log_size_mb: int = 10
    #: What the running proxy writes every few seconds for `netcorenoc-proxy status` and `test`.
    status_file: Path = field(default=_DATA / "status.json")
    #: Where the configuration was read from, for the messages that name it.
    source: str = ""


def normalize_server(text: str) -> str:
    """What an administrator types, as a URL: a bare name or address is ``https://`` (the only
    scheme a token may travel over), and a bare IPv6 address is bracketed — ``2001:db8::5`` →
    ``https://[2001:db8::5]``. ``host:port`` and ``[v6]:port`` keep their port."""
    text = text.strip()
    if "://" in text or not text:
        return text
    try:
        if ipaddress.ip_address(text).version == 6:
            return f"https://[{text}]"
    except ValueError:
        pass
    return f"https://{text}"


def _loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def check_server(url: str) -> str:
    """The server's base URL, refused unless the token would travel encrypted.

    A name, an IPv4 address or a bracketed IPv6 address (``https://[2001:db8::5]:8443``) are all
    servers. Credentials, a query or a fragment in it are refused: a password in a URL is written
    to every log that prints the configuration."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:  # an unbracketed IPv6 address, or a port that is not a number
        raise ConfigError(
            f"server = {url!r}: {exc} — write an IPv6 address in brackets, such as "
            "https://[2001:db8::5]:443"
        ) from exc
    host = parts.hostname or ""
    if parts.scheme != "https" and not (parts.scheme == "http" and _loopback(host)):
        raise ConfigError(
            f"server = {url!r}: it must be an https:// URL — the proxy's token travels with every "
            "batch (http:// is accepted only for a server on this same host)"
        )
    if not host:
        raise ConfigError(f"server = {url!r} names no host")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ConfigError(f"server = {url!r}: only scheme, host, port and path belong in it")
    if port == 0:
        raise ConfigError(f"server = {url!r}: port 0 is not a port")
    return url.rstrip("/")


def plain_source(source: str) -> str:
    """A sender's address as the appliance should see it: an IPv4 device reaching a dual-stack
    socket arrives as ``::ffff:10.0.0.5`` and is ``10.0.0.5`` — so `allowed_sources` written in
    IPv4 still applies, and the device is the same device whichever socket heard it."""
    try:
        mapped = ipaddress.ip_address(source.split("%", 1)[0])
    except ValueError:
        return source
    if isinstance(mapped, ipaddress.IPv6Address) and mapped.ipv4_mapped is not None:
        return str(mapped.ipv4_mapped)
    return source


def parse_listen(text: str) -> tuple[str, int]:
    """``0.0.0.0:162`` or ``[::]:162`` → (address, port)."""
    host, sep, port = text.strip().rpartition(":")
    if not sep or not port.isdigit() or not 1 <= int(port) <= 65535:
        raise ConfigError(f"listen = {text!r}: write it as address:port, such as 0.0.0.0:162")
    host = host.strip("[]") or "0.0.0.0"  # nosec B104 - see ProxyConfig.host
    try:
        ipaddress.ip_address(host)
    except ValueError as exc:
        raise ConfigError(f"listen = {text!r}: {host!r} is not an IP address") from exc
    return host, int(port)


def parse_allowlist(spec: str) -> list[Network] | None:
    """Comma-separated CIDRs or addresses; empty accepts every source."""
    out: list[Network] = []
    for entry in (e.strip() for e in spec.split(",")):
        if not entry:
            continue
        try:
            out.append(ipaddress.ip_network(entry, strict=False))
        except ValueError as exc:
            raise ConfigError(
                f"allowed_sources: {entry!r} is not an address or a CIDR network — for example "
                "10.20.0.0/16, 192.0.2.10; leave it empty to accept every source"
            ) from exc
    return out or None


def allowed(networks: list[Network] | None, source: str) -> bool:
    if networks is None:
        return True
    try:
        address = ipaddress.ip_address(source)
    except ValueError:
        return False
    return any(address in net for net in networks)


def read_token(path: Path) -> str:
    """The broker's token from its file, refused when other users could read it (POSIX)."""
    try:
        text = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError as exc:
        raise ConfigError(
            f"token_file = {path}: no such file — paste the broker's token into it "
            "(NetCoreNOC → the broker → Administer → New token)"
        ) from exc
    except PermissionError as exc:
        raise ConfigError(
            f"token_file = {path}: this user cannot read it — give the file to the proxy's user "
            "(in the container image: sudo chown 10162 on the host's file)"
        ) from exc
    if sys.platform != "win32" and path.stat().st_mode & 0o077:
        raise ConfigError(f"token_file = {path}: other users can read it — run: chmod 600 {path}")
    if not text.startswith("ncp_") or len(text) < 20:
        raise ConfigError(f"token_file = {path}: this is not a proxy token (it starts with ncp_)")
    return text


def load(path: Path | None, overrides: dict[str, str] | None = None) -> ProxyConfig:
    """The configuration from ``path`` (``None``: defaults only), then ``overrides``."""
    values: dict[str, str] = {}
    source = ""
    if path is not None and path.exists():
        parser = configparser.ConfigParser(interpolation=None)
        try:
            parser.read(path, encoding="utf-8")
        except configparser.Error as exc:
            raise ConfigError(f"{path}: {exc}") from exc
        if not parser.has_section("proxy"):
            raise ConfigError(f"{path}: it has no [proxy] section")
        values = {k.lower(): v.strip() for k, v in parser.items("proxy")}
        source = str(path)
    elif path is not None and overrides is not None and not overrides.get("server"):
        raise ConfigError(f"{path}: no such file — run the installer, or pass --server")
    values.update({k: v for k, v in (overrides or {}).items() if v not in (None, "")})
    unknown = set(values) - _KEYS
    if unknown:
        raise ConfigError(f"unknown setting(s): {', '.join(sorted(unknown))}")
    if not values.get("server"):
        raise ConfigError("server: name the NetCoreNOC appliance, such as https://noc.example.com")
    server = check_server(normalize_server(values["server"]))
    host, port = parse_listen(values.get("listen", "0.0.0.0:162"))
    parse_allowlist(values.get("allowed_sources", ""))
    level = values.get("log_level", "info").lower()
    if level not in LOG_LEVELS:
        raise ConfigError(f"log_level = {level!r}: one of {', '.join(LOG_LEVELS)}")
    token = os.environ.get("NETCORENOC_PROXY_TOKEN", "").strip()
    token_file = values.get("token_file", "")
    if not token:
        if not token_file:
            raise ConfigError("token_file: name the file that holds the broker's token")
        token = read_token(Path(token_file))
    spool = Path(values.get("spool_dir", str(_DATA / "spool")))
    return ProxyConfig(
        server=server,
        token=token,
        spool_dir=spool,
        host=host,
        port=port,
        max_bytes=_whole(values, "spool_max_mb", 1024, 16, 1024 * 1024) * 1024 * 1024,
        ca_file=values.get("ca_file") or None,
        http_proxy=_http_proxy(values.get("http_proxy", "")),
        allowlist=values.get("allowed_sources", ""),
        log_file=values.get("log_file", ""),
        log_level=level,
        log_size_mb=_whole(values, "log_size_mb", 10, 1, 1024),
        status_file=Path(values.get("status_file", str(spool.parent / "status.json"))),
        source=source,
    )


_KEYS = {
    "server",
    "token_file",
    "listen",
    "spool_dir",
    "spool_max_mb",
    "ca_file",
    "http_proxy",
    "allowed_sources",
    "log_file",
    "log_level",
    "log_size_mb",
    "status_file",
}


def _http_proxy(text: str) -> str:
    """``http://proxy.example.com:3128`` or empty. The token never reaches it: HTTPS is tunnelled
    through it (CONNECT) and the server's certificate is still verified end to end."""
    if not text:
        return ""
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError as exc:
        raise ConfigError(f"http_proxy = {text!r}: {exc}") from exc
    if parts.scheme != "http" or not parts.hostname or not port:
        raise ConfigError(
            f"http_proxy = {text!r}: write it as http://host:port, such as http://10.0.0.1:3128"
        )
    if parts.username or parts.password:
        raise ConfigError(f"http_proxy = {text!r}: no credentials in it")
    return f"http://{parts.netloc}"


def _whole(values: dict[str, str], key: str, default: int, low: int, high: int) -> int:
    text = values.get(key, str(default))
    if not text.isdigit() or not low <= int(text) <= high:
        raise ConfigError(f"{key} = {text!r}: a whole number from {low} to {high}")
    return int(text)

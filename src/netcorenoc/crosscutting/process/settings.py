"""Process configuration: what the appliance reads from its environment at startup.

`Settings` is read once at startup and never mutated. Each value is an environment variable with
a sane default — no config file, no flags. What an admin may change while it runs (the allowlist,
retention, the classification KPI) is kept in the database and held by `runtime.RuntimeConfig`;
Settings → System shows both, and where each value came from.
"""

from __future__ import annotations

import ipaddress
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, fields
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

# Moved to `dburl` at the 400-line module guard (ADR #542); re-exported by identity.
from netcorenoc.crosscutting.process.dburl import redact_url as redact_url
from netcorenoc.crosscutting.process.dburl import split_password as split_password

ENV_PREFIX = "NETCORENOC_"

#: Fields shown with their password removed, and fields shown only as set or not: a key's or a
#: certificate's path tells an admin nothing to act on and widens what the page discloses (F9).
_URLS = frozenset({"database_url", "database_owner_url", "db_runtime_url"})
_HIDDEN = frozenset({"secret_key_file", "secrets_key_file", "tls_cert", "tls_key"})
#: Read at startup outside the fields: password files (folded into the URLs) and the SMTP password.
_SECRET_INPUTS = (
    *(f"{url}_PASSWORD_FILE" for url in ("DATABASE", "DATABASE_OWNER", "DB_RUNTIME")),
    "SMTP_PASSWORD",
)


def read_env(suffix: str, default: str | None = None) -> str | None:
    """Read ``NETCORENOC_<suffix>``."""
    return os.environ.get(ENV_PREFIX + suffix, default)


class SettingsError(RuntimeError):
    """A configuration value the process cannot read, named so an operator can fix it (F69).

    The project already refuses two settings by name and says what to do instead. Five more —
    the two ports, the two retention horizons and the allowlist — were converted with a bare
    ``int()`` / ``float()`` / ``ip_network()``, so setting one wrongly produced a twenty-line
    traceback naming the **value** and never the **variable**. Blanking a line in ``.env`` is one
    of the cases, and ``.env.example`` is a file of lines an operator edits.
    """


def _number[T](suffix: str, default: str, convert: Callable[[str], T], expects: str) -> T:
    """Read ``NETCORENOC_<suffix>`` and convert it, or refuse in a sentence that names it."""
    raw = read_env(suffix, default)
    text = default if raw is None else raw
    try:
        return convert(text)
    except ValueError as exc:
        raise SettingsError(
            f"{ENV_PREFIX}{suffix}={text!r} is not {expects}. Unset it to use the default "
            f"({default}), or set a value that is. See docs/configure.md."
        ) from exc


def _port(suffix: str, default: int, protocol: str) -> int:
    """A port, refused **here** rather than by the socket layer.

    `NETCORENOC_HTTP_PORT=99999` used to reach `sock.bind()` and come back as
    `OverflowError: bind(): port must be 0-65535` from inside asyncio, after the appliance had
    already logged that it was listening. The range is a property of a port, so it belongs with
    the reader that produces one.
    """
    value = _number(suffix, str(default), int, f"a whole number of a {protocol} port")
    if not 1 <= value <= 65535:
        raise SettingsError(
            f"{ENV_PREFIX}{suffix}={value} is outside the range of a {protocol} port (1-65535). "
            f"Unset it to use the default ({default}). See docs/configure.md."
        )
    return value


def _non_negative(suffix: str, default: float) -> float:
    """A duration in seconds, refused by name when it is not a number or is negative."""
    value = _number(suffix, str(default), float, "a number of seconds")
    if value < 0 or value != value:  # NaN is not a duration either
        raise SettingsError(
            f"{ENV_PREFIX}{suffix}={value} is not a duration (0 or more seconds). Unset it to use "
            f"the default ({default}). See docs/configure.md."
        )
    return value


def _positive(suffix: str, default: float) -> float:
    """A quantity that must be more than zero and finite (a KPI of 0 s is every trap late)."""
    value = _number(suffix, str(default), float, "a number of seconds")
    if not value > 0 or value == float("inf"):  # NaN, 0, negatives and infinity are refused
        raise SettingsError(
            f"{ENV_PREFIX}{suffix}={value} is not a duration above 0 seconds. Unset it to use the "
            f"default ({default}). See docs/configure.md."
        )
    return value


def _choice(suffix: str, default: int, allowed: tuple[int, ...]) -> int:
    """A whole number from a short list, refused by name otherwise."""
    value = _number(suffix, str(default), int, "a whole number")
    if value not in allowed:
        raise SettingsError(
            f"{ENV_PREFIX}{suffix}={value} is not one of {', '.join(map(str, allowed))}. Unset it "
            f"to use the default ({default}). See docs/configure.md."
        )
    return value


def _tls(cert: str, key: str) -> None:
    """Both or neither, and both readable — refused by name (F69).

    Setting only one was worse than a plain failure: `tls_enabled` requires **both**, so the
    appliance decided it was serving plain HTTP — telling admins so through `operator_warnings` —
    while uvicorn was handed the certificate anyway and died on it. One setting, two components
    disagreeing about what it meant.
    """
    if bool(cert) != bool(key):
        present, missing = ("TLS_CERT", "TLS_KEY") if cert else ("TLS_KEY", "TLS_CERT")
        raise SettingsError(
            f"{ENV_PREFIX}{present} is set and {ENV_PREFIX}{missing} is not. Built-in TLS needs "
            f"both; set {ENV_PREFIX}{missing}, or unset {ENV_PREFIX}{present} to serve plain HTTP. "
            f"See docs/configure.md."
        )
    for suffix, path in (("TLS_CERT", cert), ("TLS_KEY", key)):
        if path and not os.access(path, os.R_OK):
            raise SettingsError(
                f"{ENV_PREFIX}{suffix}={path!r} cannot be read. It is a path **inside the "
                f"container or on the host the appliance runs on**; check the mount and the "
                f"permissions. See docs/configure.md."
            )


def _database_url(url: str, password_file: str, name: str = "DATABASE") -> str:
    """The PostgreSQL URL, with the password from ``password_file`` when one is named (ADR #452).

    The file is how a Docker or Kubernetes secret reaches the process without sitting in its
    environment, where ``docker inspect`` and ``/proc/<pid>/environ`` would show it.
    """
    try:
        parts = urlsplit(url)
    except ValueError as exc:  # ADR #540: `h1,[fd00::2]:5432` — Python and asyncpg refuse it
        raise SettingsError(
            f"{ENV_PREFIX}{name}_URL cannot be read ({exc}). With several hosts, write an IPv6 "
            "host first, or name the hosts in the query (?host=h1,fd00::2&port=5432,5432). "
            "See docs/configure.md."
        ) from None
    if parts.scheme not in ("postgresql", "postgres"):
        raise SettingsError(
            f"{ENV_PREFIX}{name}_URL must be a postgresql:// URL (got scheme {parts.scheme!r}). "
            "See docs/configure.md."
        )
    if not password_file:
        return url
    try:
        password = Path(password_file).read_text().strip()
    except OSError as exc:
        raise SettingsError(
            f"{ENV_PREFIX}{name}_PASSWORD_FILE={password_file!r} cannot be read ({exc.strerror})."
            " It is a path inside the container or on the host; check the mount and the "
            "permissions. See docs/configure.md."
        ) from exc
    user = quote(parts.username or "", safe="")
    host = parts.netloc.rsplit("@", 1)[-1]
    netloc = f"{user}:{quote(password, safe='')}@{host}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def _pod_name(text: str) -> str | None:
    return text if re.fullmatch(r"[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?", text) else None


def _cidr(text: str) -> str | None:
    """An address or network, written as `ipaddress` normalises it (uvicorn refuses host bits)."""
    try:
        return str(ipaddress.ip_network(text, strict=False))
    except ValueError:
        return None


def _listed(suffix: str, value: str, valid: Callable[[str], str | None], what: str) -> str:
    """A comma-separated list, each item checked and normalised; refused by name at the first that
    is not one."""
    items = []
    for item in filter(None, (part.strip() for part in value.split(","))):
        if (normal := valid(item)) is None:
            raise SettingsError(
                f"{ENV_PREFIX}{suffix}: {item!r} is not {what}. See docs/configure.md."
            )
        items.append(normal)
    return ",".join(items)


def _identifier(suffix: str, value: str) -> str:
    """A role or schema name: lower-case letters, digits and _, or empty."""
    if value and not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", value):
        raise SettingsError(
            f"{ENV_PREFIX}{suffix}={value!r} is not a role name: lower-case letters, digits and _, "
            "starting with a letter or _. See docs/configure.md."
        )
    return value


def _count(suffix: str, default: int, low: int, high: int) -> int:
    """A whole number in ``[low, high]``, refused by name otherwise."""
    value = _number(suffix, str(default), int, "a whole number")
    if not low <= value <= high:
        raise SettingsError(
            f"{ENV_PREFIX}{suffix}={value} is outside {low}-{high}. Unset it to use the default "
            f"({default}). See docs/configure.md."
        )
    return value


@dataclass(frozen=True)
class Settings:
    """All configuration is environment variables with sane defaults — nothing else."""

    # ADR #452: the PostgreSQL database and the schema in it. The password may come from a file
    # (a Docker secret) instead of the URL; `database_url` is then the URL with it filled in, so
    # only `redact_url(database_url)` is ever logged or shown.
    database_url: str = "postgresql://netcorenoc@localhost:5432/netcorenoc"
    db_schema: str = "netcorenoc"
    # Connections API reads run on, besides the one writer; and asyncpg's prepared-statement cache
    # per connection (0 disables it, for a proxy that cannot keep prepared statements). A pooler in
    # transaction mode is unsupported either way: the instance lock is a session lock (ADR #452).
    db_readers: int = 4
    db_statement_cache: int = 1024
    # ADR #540: each host of the URL is given this long to answer, and a connection whose server
    # went silent is given up after this long, so a failover is followed in seconds, not minutes.
    db_connect_timeout_s: float = 10.0
    db_tcp_user_timeout_s: float = 30.0
    # ADR #542: a second appliance on the schema waits for it as a standby instead of refusing;
    # a leader that has not reached the database for `watchdog_s` steps down (0: never), and the
    # database ends a leader's session silent that long, so a frozen leader loses the lock.
    standby: bool = False
    watchdog_s: float = 0.0
    # ADR #542, on Kubernetes: the StatefulSet's pods the leader labels and resizes (the chart
    # names them, as its Role's resourceNames do); and the proxies (CIDRs) whose X-Forwarded-For
    # and X-Forwarded-Proto are believed, so a login is throttled and audited by the client's
    # address, not the Gateway's.
    kube_pods: str = ""
    trusted_proxies: str = ""
    # ADR #542: the CloudNativePG cluster the chart made, read for the failover and backup checks.
    kube_database: str = ""
    # ADR #453: the schema owner, when it is not the role the appliance runs as. Set, migrations
    # run as this role at start and the appliance runs as `database_url`'s, which may not alter,
    # drop or truncate anything; unset, one role does both.
    database_owner_url: str = ""
    # ADR #453: the runtime role `db migrate` grants the appliance's privileges to, when it runs
    # as the owner and the appliance runs as another role (the Compose recipe).
    db_runtime_role: str = ""
    # ADR #576: that role's own URL. Given, `db migrate` makes the role, on a managed database.
    db_runtime_url: str = ""
    # ADR #540: the backup service's role, which `db migrate` lets record its runs (and no more).
    db_backup_role: str = ""
    # Files the appliance keeps on its own disk: the trap spool (ADR #450) and the secret key
    # (ADR #453), which the database server never sees.
    data_dir: str = "."
    secret_key_file: str = ""
    # ADR #455: the second key a device credential is sealed under, kept apart from the first; and
    # how often the vault checks that each credential's endpoint answers (0: never; ADR #457).
    secrets_key_file: str = ""
    noc_check_s: float = 300.0
    trap_host: str = "0.0.0.0"  # nosec B104 - a trap destination must listen externally
    trap_port: int = 162
    http_host: str = "0.0.0.0"  # nosec B104 - the UI/API serve the operator LAN
    http_port: int = 8080
    allowlist: str = ""
    retention_days: float = 7.0
    audit_retention_days: float = 365.0
    # v0.28.0 (ADR #431): how long an active alarm may be silent before its next trap is a new
    # occurrence rather than a repeat. 0 turns the rule off.
    rearm_s: float = 3600.0
    # ADR #451: the classification KPI's defaults — each trap classified within the target of its
    # own arrival, and never later than the limit. Counted, never enforced by discarding a trap
    # (`engine/operate/deadline.py`); an admin's saved values override both.
    kpi_target_s: float = 60.0
    kpi_limit_s: float = 120.0
    # ADR #449: 1 receives and decodes traps in a separate process; 0 keeps the receiver in the
    # main process, without the spool (development, and hosts without POSIX descriptors).
    ingest_processes: int = 1
    # ADR #450: where accepted traps are spooled before they are classified ("" is a `spool`
    # directory in `data_dir`), and how large the spool may grow.
    spool_dir: str = ""
    spool_max_mb: float = 2048.0
    tls_cert: str = ""
    tls_key: str = ""
    log_json: bool = False

    @classmethod
    def from_env(cls) -> Settings:
        def s(suffix: str, default: str) -> str:
            got = read_env(suffix, default)
            return got if got is not None else default

        tls_cert, tls_key = s("TLS_CERT", cls.tls_cert), s("TLS_KEY", cls.tls_key)
        _tls(tls_cert, tls_key)
        target = _positive("KPI_TARGET_S", cls.kpi_target_s)
        limit = _positive("KPI_LIMIT_S", cls.kpi_limit_s)
        if target > limit:
            raise SettingsError(
                f"{ENV_PREFIX}KPI_TARGET_S={target} is later than {ENV_PREFIX}KPI_LIMIT_S={limit}. "
                "The target is where a trap should be classified by; the limit, the latest it may "
                "be. See docs/configure.md."
            )
        schema = s("DB_SCHEMA", cls.db_schema)
        if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", schema):
            raise SettingsError(
                f"{ENV_PREFIX}DB_SCHEMA={schema!r} is not a schema name: lower-case letters, "
                "digits and _, starting with a letter or _. See docs/configure.md."
            )
        return cls(
            database_url=_database_url(
                s("DATABASE_URL", cls.database_url), s("DATABASE_PASSWORD_FILE", "")
            ),
            db_schema=schema,
            database_owner_url=(
                _database_url(owner, s("DATABASE_OWNER_PASSWORD_FILE", ""), "DATABASE_OWNER")
                if (owner := s("DATABASE_OWNER_URL", ""))
                else ""
            ),
            db_runtime_role=_identifier("DB_RUNTIME_ROLE", s("DB_RUNTIME_ROLE", "")),
            db_runtime_url=(
                _database_url(runtime, s("DB_RUNTIME_PASSWORD_FILE", ""), "DB_RUNTIME")
                if (runtime := s("DB_RUNTIME_URL", ""))
                else ""
            ),
            db_backup_role=_identifier("DB_BACKUP_ROLE", s("DB_BACKUP_ROLE", "")),
            db_readers=_count("DB_READERS", cls.db_readers, 1, 64),
            db_statement_cache=_count("DB_STATEMENT_CACHE", cls.db_statement_cache, 0, 100_000),
            db_connect_timeout_s=_positive("DB_CONNECT_TIMEOUT_S", cls.db_connect_timeout_s),
            db_tcp_user_timeout_s=_positive("DB_TCP_USER_TIMEOUT_S", cls.db_tcp_user_timeout_s),
            standby=bool(_choice("STANDBY", int(cls.standby), (0, 1))),
            watchdog_s=_non_negative("WATCHDOG_S", cls.watchdog_s),
            kube_pods=_listed("KUBE_PODS", s("KUBE_PODS", ""), _pod_name, "a pod name"),
            kube_database=_listed("KUBE_DATABASE", s("KUBE_DATABASE", ""), _pod_name, "a name"),
            trusted_proxies=_listed(
                "TRUSTED_PROXIES", s("TRUSTED_PROXIES", ""), _cidr, "an address or CIDR"
            ),
            data_dir=s("DATA_DIR", cls.data_dir),
            secret_key_file=s("SECRET_KEY_FILE", cls.secret_key_file),
            secrets_key_file=s("SECRETS_KEY_FILE", cls.secrets_key_file),
            noc_check_s=_non_negative("NOC_CHECK_S", cls.noc_check_s),
            trap_host=s("TRAP_HOST", cls.trap_host),
            trap_port=_port("TRAP_PORT", cls.trap_port, "UDP"),
            http_host=s("HTTP_HOST", cls.http_host),
            http_port=_port("HTTP_PORT", cls.http_port, "TCP"),
            allowlist=s("ALLOWLIST", cls.allowlist),
            retention_days=_number(
                "RETENTION_DAYS", str(cls.retention_days), float, "a number of days"
            ),
            audit_retention_days=_number(
                "AUDIT_RETENTION_DAYS", str(cls.audit_retention_days), float, "a number of days"
            ),
            rearm_s=_non_negative("REARM_S", cls.rearm_s),
            kpi_target_s=target,
            kpi_limit_s=limit,
            ingest_processes=_choice("INGEST_PROCESSES", cls.ingest_processes, (0, 1)),
            spool_dir=s("SPOOL_DIR", cls.spool_dir),
            spool_max_mb=_positive("SPOOL_MAX_MB", cls.spool_max_mb),
            tls_cert=tls_cert,
            tls_key=tls_key,
            log_json=s("LOG_JSON", "") not in ("", "0", "false", "False"),
        )

    @property
    def spool_path(self) -> Path:
        """`NETCORENOC_SPOOL_DIR`, or a ``spool`` directory in `NETCORENOC_DATA_DIR` (ADR #450)."""
        return Path(self.spool_dir or Path(self.data_dir) / "spool").resolve()

    @property
    def secret_key_path(self) -> Path:
        """`NETCORENOC_SECRET_KEY_FILE`, or ``secret.key`` in `NETCORENOC_DATA_DIR` (ADR #453)."""
        return Path(self.secret_key_file or Path(self.data_dir) / "secret.key").resolve()

    @property
    def secrets_key_path(self) -> Path:
        """`NETCORENOC_SECRETS_KEY_FILE`, or ``secrets.key`` in `NETCORENOC_DATA_DIR` (ADR #455)."""
        return Path(self.secrets_key_file or Path(self.data_dir) / "secrets.key").resolve()

    @property
    def proxies(self) -> list[str]:
        """`NETCORENOC_TRUSTED_PROXIES`, as uvicorn's ``forwarded_allow_ips`` (ADR #542)."""
        return self.trusted_proxies.split(",") if self.trusted_proxies else []

    @property
    def tls_enabled(self) -> bool:
        return bool(self.tls_cert and self.tls_key)

    def effective(self) -> list[dict[str, object]]:
        """Every variable this process reads: its value as it runs, and whether it came from the
        environment or is the default. Settings → System shows these; secrets only as set or not."""

        def row(suffix: str, value: object) -> dict[str, object]:
            origin = "env" if ENV_PREFIX + suffix in os.environ else "default"
            return {"name": ENV_PREFIX + suffix, "value": value, "origin": origin}

        rows = []
        for field in fields(self):
            value = getattr(self, field.name)
            if field.name in _URLS:
                value = redact_url(value) if value else ""
            elif field.name in _HIDDEN:
                value = "set" if value else ""
            rows.append(row(field.name.upper(), value))
        rows += [row(suffix, "set" if read_env(suffix) else "") for suffix in _SECRET_INPUTS]
        return rows

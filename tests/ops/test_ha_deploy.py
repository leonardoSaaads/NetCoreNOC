"""The HA pair as committed: `docker-compose.ha.yml` and `deploy/ha/` (ADR #540, phase 2).

Text-based (one runs the backup script's stop trap under `/bin/sh`) and stdlib-only, like
`test_deploy.py`. These guard what the lab failover runs measured and what the appliance relies
on:

- every container added for HA is as hardened as the appliance's own;
- no secret and no floating image tag or unhashed package is in the overlay;
- the appliance, its migrations and its backup reach the database only through a multi-host URL
  that follows the primary;
- Patroni keeps the synchronous standby, the failsafe, `pg_rewind` and the backup's permanent slot;
- HAProxy routes only to the member whose Patroni answers `/primary`;
- the backup service flushes each WAL write and stops at once when Docker asks.
"""

from __future__ import annotations

import os
import re
import signal
import subprocess
from pathlib import Path

import paths

REPO_ROOT = paths.REPO_ROOT
OVERLAY = "docker-compose.ha.yml"
HARDENING = ("read_only: true", "cap_drop:\n", "- ALL", "no-new-privileges:true")


def _read(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


def _blocks(text: str, indent: int) -> dict[str, str]:
    """Each `name:` at exactly `indent` spaces, with the lines under it (comments dropped)."""
    out: dict[str, str] = {}
    name = None
    head = re.compile(r"^" + " " * indent + r"([A-Za-z0-9_-]+):")
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        match = head.match(line)
        if match:
            name = match.group(1)
            out[name] = ""
        elif name is not None and (not line.strip() or line.startswith(" " * (indent + 1))):
            out[name] += line + "\n"
        elif line.strip():
            name = None
    return out


def _services() -> dict[str, str]:
    text = _read(OVERLAY)
    services = text[text.index("\nservices:\n") :]
    return _blocks(services[: services.index("\nnetworks:\n")], 2)


def test_every_container_the_overlay_adds_runs_hardened() -> None:
    anchors = _blocks(_read(OVERLAY), 0)
    for anchor in ("x-etcd", "x-member"):
        for directive in HARDENING:
            assert directive in anchors[anchor], f"{anchor} lacks {directive!r}"
    services = _services()
    merged = {
        "etcd1": "*etcd",
        "etcd2": "*etcd",
        "etcd3": "*etcd",
        "pg1": "*member",
        "pg2": "*member",
    }
    for name, anchor in merged.items():
        assert f"<<: {anchor}" in services[name], f"{name} does not take {anchor}'s hardening"
    for directive in HARDENING:
        assert directive in services["haproxy"], f"haproxy lacks {directive!r}"
    assert 'user: "65532:65532"' in anchors["x-etcd"], "etcd must not run as root"
    assert "USER postgres" in _read("deploy/ha/Dockerfile"), "Patroni must not run as root"


def test_the_overlay_holds_no_secret_and_pins_what_it_runs() -> None:
    text = _read(OVERLAY)
    assert "BEGIN " not in text and "PRIVATE KEY" not in text
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        # ETCD_INITIAL_CLUSTER_TOKEN names the cluster; it guards nothing.
        assert not re.search(r"(PASSWORD|SECRET|(?<!CLUSTER_)TOKEN)\w*\s*[:=]\s*\S", line), line
    images = re.findall(r"^\s*image:\s*(\S+)", text, re.M)
    assert images, "no image found: the parser read nothing"
    for image in images:
        assert re.search(r":[\w.-]+$", image) and not image.endswith(":latest"), image
    requirements = [
        line
        for line in _read("deploy/ha/requirements.txt").splitlines()
        if re.match(r"^[A-Za-z0-9_.-]+==", line)
    ]
    assert len(requirements) >= 10, "the Patroni lock file lists too few packages to be whole"
    assert "--require-hashes" in _read("deploy/ha/Dockerfile")
    assert "patroni==" in " ".join(requirements)
    entry = _read("deploy/ha/entrypoint.sh")
    assert "umask 077" in entry and "exec patroni" in entry


def test_the_appliance_its_migrations_and_its_backup_follow_the_primary() -> None:
    services = _services()
    multi_host = "@pg1:5432,pg2:5432/netcorenoc?target_session_attrs=read-write"
    for name in ("db-migrate", "db-import", "netcorenoc"):
        assert multi_host in services[name], f"{name} does not follow the primary"
    assert "PGHOST: pg1,pg2" in services["backup"]
    assert "PGTARGETSESSIONATTRS: read-write" in services["backup"]
    assert 'profiles: ["single-database"]' in services["postgres"], "two databases would run"
    networks = _read(OVERLAY)[_read(OVERLAY).index("\nnetworks:\n") :]
    assert re.search(r"\n  dcs:\n(?:\s*#.*\n)*    internal: true", networks), "etcd reachable"


def test_patroni_keeps_the_guarantees_the_appliance_relies_on() -> None:
    patroni = "\n".join(
        line
        for line in _read("deploy/ha/patroni.yml").splitlines()
        if not line.lstrip().startswith("#")
    )
    for setting in (
        "synchronous_mode: true",  # a failover loses no committed trap
        "failsafe_mode: true",  # an etcd outage alone does not demote a healthy primary
        "use_pg_rewind: true",  # the old primary rejoins as a standby
        "use_slots: true",
        "netcorenoc_wal:",  # the backup's slot, kept on every member
        'summarize_wal: "on"',  # incremental base backups
        "max_slot_wal_keep_size:",  # a dead receiver cannot fill the disk
    ):
        assert setting in patroni, f"patroni.yml lost {setting!r}"
    assert " trust" not in patroni and " md5" not in patroni, "only scram-sha-256 may authenticate"
    haproxy = _read("deploy/ha/haproxy.cfg")
    assert "http-check send meth GET uri /primary" in haproxy
    assert "on-marked-down shutdown-sessions" in haproxy
    servers = re.findall(r"^\s*server (pg\d) \S+ .*check port 8008", haproxy, re.M)
    assert servers == ["pg1", "pg2"], servers


def test_the_backup_service_flushes_each_write_and_stops_at_once(tmp_path: Path) -> None:
    script = _read("deploy/backup/netcorenoc-backup.sh")
    # Without --synchronous a WAL segment is fsynced only when it closes: minutes of traps.
    assert re.search(r"pg_receivewal -D \S+ --slot=\S+ --synchronous", script)
    # The stop trap, run as the service runs it: `kill 0` reaches the shell that sent it, so a trap
    # that does not ignore the signal first runs again and again until Docker's SIGKILL.
    traps = re.findall(r"^\s*(trap '.*' TERM INT)$", script, re.M)
    assert len(traps) == 1, traps
    harness = tmp_path / "stop.sh"
    harness.write_text(
        'log() { echo "$*"; }\n'
        f"{traps[0]}\n"
        "while :; do sleep 1; done &\n"
        "echo ready\n"
        "while :; do sleep 30 & wait $! || true; done\n",
        encoding="utf-8",
    )
    # Its own session, so `kill 0` reaches only the harness and its children.
    with subprocess.Popen(
        ["/bin/sh", str(harness)], stdout=subprocess.PIPE, text=True, start_new_session=True
    ) as shell:
        assert shell.stdout is not None and shell.stdout.readline() == "ready\n"
        shell.send_signal(signal.SIGTERM)
        try:
            out, _ = shell.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(shell.pid, signal.SIGKILL)
            out, _ = shell.communicate()
        assert shell.returncode == 0 and out.count("stopping") == 1, (shell.returncode, out[:200])

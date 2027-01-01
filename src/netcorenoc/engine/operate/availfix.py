"""Beside each check that is not OK, the one thing that puts it right (ADR #556).

Config → Availability is read by someone who may not know what a WAL receiver is. A
check that says *Act now* therefore carries a **fix**: one button, labelled with what it does, and
one of four kinds the console knows how to run:

* ``act`` — the appliance does it, after a click: ``backup`` takes a backup now (a CloudNativePG
  ``Backup`` on Kubernetes; on Compose a request the backup service takes within a minute), and
  ``drill`` rehearses a restore on Compose (the backup service restores the newest backup into a
  scratch directory, starts a server on it, reads it back and records the drill, timed);
* ``go`` — the screen where it is set (a broker's silence, how long history is kept);
* ``copy`` — a command to run on the server, copied with one click (``sudo netcorenoc …``,
  `deploy/install/netcorenoc-ctl`), for what the appliance must not do itself: it holds no Docker
  socket and no cluster-admin token;
* ``monitor`` — the address an uptime monitor should call, copied with one click.

A check that is OK, or that cannot be put right from here, carries none. Neither do a **managed**
database's recovery to a moment and its failover, which are its provider's (ADR #576): the installer
has no command for them. What the provider did is recorded, so the screen stops asking.
"""

from __future__ import annotations

from typing import Any

__all__ = ["attach"]

SYSTEM = "#/settings/"
#: The installer, again, with the settings it kept: backups to S3-compatible storage.
OFF_CLUSTER = "sudo netcorenoc reconfigure --backup s3"
#: Kubernetes with the database outside it (``database.mode: external``).
MANAGED = "managed"
#: Records, in the leader's pod, what ran at the provider (the kind follows).
RECORD = "kubectl exec {} -c netcorenoc -- python -m netcorenoc availability record --tool provider"


def _provider(key: str, state: str, pod: str) -> dict[str, Any] | None:
    """The fix of a check on a managed database: to record what its provider did."""
    if state != "warn" or key not in ("backup", "drill"):
        return None
    if key == "backup":
        return {"label": "Record the provider's backup", "copy": f"{RECORD.format(pod)} backup"}
    return {
        "label": "Record a restore you rehearsed",
        "copy": f"{RECORD.format(pod)} restore-drill",
    }


def _fix(check: dict[str, Any], where: str, backups: bool, pod: str) -> dict[str, Any] | None:
    key, state = check["key"], check["state"]
    if state == "ok" or state == "unknown":
        return None
    if key == "probe":
        return {"label": "Copy the address to monitor", "monitor": "/readyz"}
    if key == "disk" and state == "warn":
        return {"label": "Keep less history", "go": SYSTEM + "retention"}
    if key == "spool" and state == "warn":
        return {"label": "See the trap pipeline", "go": "#/"}
    if key.startswith("broker:"):
        return {"label": "Open the broker", "go": f"#/brokers/{key.split(':', 1)[1]}/availability"}
    if key == "sources" and state == "warn":
        return {"label": "Review the trap sources", "go": SYSTEM + "general"}
    if where == MANAGED:
        return _provider(key, state, pod)
    if key == "backup" and state == "warn":
        if where == "kubernetes" and not backups:
            return {"label": "Send backups off the cluster", "copy": OFF_CLUSTER}
        if where == "host":
            return {
                "label": "Back up now",
                "copy": "sudo systemctl start netcorenoc-backup.service",
            }
        return {"label": "Back up now", "act": "backup"}
    if key == "drill" and state == "warn":
        if where == "containers":
            return {"label": "Rehearse a restore", "act": "drill"}
        return {"label": "Rehearse a restore", "copy": "sudo netcorenoc restore-drill"}
    if key == "archive" and where != "host":
        if where == "kubernetes":
            return {"label": "Send backups off the cluster", "copy": OFF_CLUSTER}
        return {"label": "Start the backup service", "copy": "sudo netcorenoc restart backup"}
    if key == "failover" and state == "off" and where == "kubernetes":
        return {"label": "Add a node", "copy": "sudo netcorenoc nodes add"}
    return None


def attach(
    checks: list[dict[str, Any]], where: str, backups: bool, pod: str = ""
) -> list[dict[str, Any]]:
    """``checks`` with a ``fix`` on each one that has one and does not bring its own: ``where`` is
    `topology.platform`'s word (``kubernetes``, or :data:`MANAGED` with the ``pod`` a command runs
    in, as ``kubectl exec`` takes it), ``backups`` whether a backup service is configured at all."""
    out = []
    for check in checks:
        fix = check.get("fix") or _fix(check, where, backups, pod)
        out.append({**check, "fix": fix} if fix else check)
    return out

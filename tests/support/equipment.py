"""Equipment an engineer reaches through the VPN: real SSH and SFTP on this machine, and the
credential the vault keeps for it.
"""

from __future__ import annotations

import copy
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import asyncssh
import test_noc_automation as automation

PASSWORD = "s3cret-optical"
STEP = automation.STEP


class _Server(asyncssh.SSHServer):
    def begin_auth(self, username: str) -> bool:
        return True

    def password_auth_supported(self) -> bool:
        return True

    def validate_password(self, username: str, password: str) -> bool:
        return username == "noc" and password == PASSWORD


@asynccontextmanager
async def serving(root: Path, says: Callable[[str], str | bytes]) -> AsyncIterator[int]:
    """A device that answers each command with what ``says`` gives, and serves ``root`` by SFTP;
    its port."""

    async def answer(process: Any) -> None:
        said = says(process.command or "")
        process.stdout.write(said.encode() if isinstance(said, str) else said)
        process.exit(0)

    server = await asyncssh.create_server(
        _Server,
        "127.0.0.1",
        0,
        server_host_keys=[asyncssh.generate_private_key("ssh-ed25519")],
        process_factory=answer,
        encoding=None,
        sftp_factory=lambda chan: asyncssh.SFTPServer(chan, chroot=str(root).encode()),
    )
    try:
        yield int(server.sockets[0].getsockname()[1])
    finally:
        server.close()
        await server.wait_closed()


async def credential(
    estate: Any, port: int, level: str = "diagnostic", customer: str | None = None
) -> None:
    """The device's credential in the vault, which agents and routines may use."""
    whose = {} if customer is None else {"customer_id": estate.customers[customer]}
    made = await estate.admin.post(
        "/api/noc/secrets",
        json={
            "name": "line system",
            "kind": "ssh_password",
            "access_level": level,
            "host": "127.0.0.1",
            "port": port,
            "monitor": False,
            "fields": {"username": "noc", "password": PASSWORD},
            **whose,
        },
    )
    assert made.status_code == 200, made.text
    on = await estate.admin.post(
        f"/api/noc/secrets/{made.json()['id']}/agents", json={"enabled": True, "stepup": STEP}
    )
    assert on.status_code == 200, on.text


async def stored(estate: Any, document: dict[str, Any], **changed: Any) -> int:
    """The routine kept, on this machine's device, with some of its steps changed."""
    doc = copy.deepcopy(document)
    doc["inputs"]["host"]["default"] = "127.0.0.1"
    for step, change in changed.items():
        doc["steps"][step].update(change)
    made = await estate.admin.post("/api/noc/playbooks", json={"document": doc})
    assert made.status_code == 200, made.text
    return int(made.json()["id"])


async def run(estate: Any, routine: int, sid: int, **inputs: Any) -> dict[str, Any]:
    """The routine asked for on a case, and what it answered."""
    ran = await estate.admin.post(
        f"/api/noc/playbooks/{routine}/run", json={"situation_id": sid, "inputs": inputs}
    )
    assert ran.status_code == 200, ran.text
    return dict(ran.json())

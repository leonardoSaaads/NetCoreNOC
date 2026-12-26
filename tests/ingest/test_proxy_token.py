"""ADR #562 — the proxy without a token yet, or with the wrong one: it waits, it does not die.

A container whose token file held the page's example (``ncp_…``) used to exit and be started again
for ever, losing every trap sent meanwhile. Now:

* it receives and keeps the traps, says what is missing, and connects as soon as the file holds the
  token — nothing to restart — and the same when a new token replaces the old one;
* ``netcorenoc-proxy token`` keeps what is pasted or piped in, readable by the proxy's user alone,
  and refuses anything that is not a token;
* a proxy started as root for the trap port alone gives root up before it reads anything.
"""

from __future__ import annotations

import io
import json
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from netcorenoc.proxy import cli, config, credential, forwarder, package, service

TOKEN = "ncp_" + "A" * 43
NEXT = "ncp_" + "B" * 43


class Door:
    """The server: it takes the batches of whoever sends the token it knows."""

    def __init__(self, conf: config.ProxyConfig, token: str) -> None:
        self.conf, self.token = conf, token
        self.taken = 0

    def post(self, body: bytes) -> tuple[int, dict[str, object]]:
        batch = json.loads(body)
        if self.conf.credential() != self.token:
            return 401, {"detail": "unknown proxy token"}
        self.taken += len(batch["records"])
        return 200, {"accepted": batch["last"]}


def _until(what: object, seconds: float = 8.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if callable(what) and what():
            return True
        time.sleep(0.02)
    return False


def test_a_proxy_without_its_token_keeps_the_traps_and_connects_when_it_comes(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, "netcorenoc.proxy")
    file = tmp_path / "proxy.token"
    file.write_text("ncp_…\n")  # the example, copied as it stood on the page
    file.chmod(0o600)
    conf = config.ProxyConfig(
        server="http://127.0.0.1:8080", token_file=file, spool_dir=tmp_path / "spool"
    )
    door = Door(conf, TOKEN)
    proxy = forwarder.Forwarder(conf, door.post)
    sender = threading.Thread(target=proxy.forward, daemon=True)
    sender.start()
    try:
        proxy.admit([(b"\x30\x03\x02\x01\x01", "10.0.0.1", 40000)])
        assert _until(lambda: proxy.last_error)
        assert "this is an example" in str(proxy.last_error)
        assert "netcorenoc-proxy token" in str(proxy.last_error)
        assert proxy.backlog == 1 and door.taken == 0
        credential.save_token(file, TOKEN, conf.spool_dir)
        assert _until(lambda: door.taken == 1), "the token is used with nothing restarted"
        assert _until(lambda: proxy.last_ok_at)
        door.token = NEXT  # a new one was issued on the broker's page: the old stops at once
        proxy.admit([(b"\x30\x03\x02\x01\x02", "10.0.0.1", 40000)])
        assert _until(lambda: "HTTP 401" in str(proxy.last_error))
        credential.save_token(file, f"  '{NEXT}'\n", conf.spool_dir)  # pasted with its quotes
        assert _until(lambda: door.taken == 2) and proxy.backlog == 0
    finally:
        proxy.stop.set()
        sender.join(timeout=5)
        proxy.close()
    assert TOKEN not in caplog.text and NEXT not in caplog.text


def test_a_new_reason_is_logged_at_once_and_an_old_one_is_not_repeated(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whoever corrects one thing and meets the next must read it in the log: a token file others
    can read was refused in silence, because the first reason had already been said enough."""
    monkeypatch.setattr(forwarder, "BACKOFF_S", (0.01, 0.01))
    monkeypatch.setattr(forwarder, "SAID_EVERY", 10**9)
    caplog.set_level(logging.WARNING, "netcorenoc.proxy")
    conf = config.ProxyConfig(server="http://127.0.0.1:8080", token=TOKEN, spool_dir=tmp_path)
    failures = 0

    def post(body: bytes) -> tuple[int, dict[str, object]]:
        nonlocal failures
        failures += 1
        raise ConnectionError("no token yet" if failures % 20 else "others can read the token")

    proxy = forwarder.Forwarder(conf, post)
    sender = threading.Thread(target=proxy.forward, daemon=True)
    sender.start()
    try:
        assert _until(lambda: failures > 60)
    finally:
        proxy.stop.set()
        sender.join(timeout=5)
        proxy.close()
    assert caplog.text.count("others can read the token") == 1
    assert caplog.text.count("no token yet") == 2  # one for each step of the back-off, then quiet


def test_the_proxy_says_it_is_alive_as_soon_as_it_starts(tmp_path: Path) -> None:
    conf = config.ProxyConfig(
        server="http://127.0.0.1:8080", token=TOKEN, spool_dir=tmp_path / "spool"
    )
    calls: list[bytes] = []

    def post(body: bytes) -> tuple[int, dict[str, object]]:
        calls.append(body)
        return 200, {}

    proxy = forwarder.Forwarder(conf, post)
    sender = threading.Thread(target=proxy.forward, daemon=True)
    sender.start()
    try:
        assert _until(lambda: calls, 2.0), "the broker's page waits for this, not for a minute"
    finally:
        proxy.stop.set()
        sender.join(timeout=5)
        proxy.close()


def test_the_token_command_keeps_a_token_and_nothing_else(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("NETCORENOC_PROXY_TOKEN", raising=False)
    file = tmp_path / "proxy.token"
    argv = ["--server", "http://localhost", "--token-file", str(file), "token"]
    for typed, words in (("", "no token yet"), ("hunter2", "ncp_"), ("ncp_…", "example")):
        monkeypatch.setattr(sys, "stdin", io.StringIO(typed))
        assert cli.main(argv) == 2
        assert words in capsys.readouterr().err
        assert not file.exists()
    monkeypatch.setattr(sys, "stdin", io.StringIO(TOKEN + "\r\n"))
    assert cli.main(argv) == 0
    assert TOKEN not in capsys.readouterr().out
    assert credential.read_token(file) == TOKEN
    assert file.stat().st_mode & 0o777 == 0o600


def test_a_token_in_the_environment_that_is_not_one_is_said_at_the_start(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NETCORENOC_PROXY_TOKEN", "ncp_…")
    with pytest.raises(config.ConfigError, match="NETCORENOC_PROXY_TOKEN: this is an example"):
        config.load(None, {"server": "http://localhost"})
    monkeypatch.delenv("NETCORENOC_PROXY_TOKEN")
    monkeypatch.setenv("NETCORENOC_PROXY_RUN_AS", "root")
    with pytest.raises(config.ConfigError, match="a numeric user"):
        config.load(None, {"server": "http://localhost"})


@pytest.mark.skipif(os.geteuid() != 0, reason="only root can give root up")
def test_root_is_given_up_for_good() -> None:
    done = subprocess.run(
        [
            sys.executable,
            "-c",
            "import os; from netcorenoc.proxy.service import drop_privileges as d; d('10162')\n"
            "print(os.getuid(), os.geteuid(), os.getgid(), os.getgroups())\n"
            "try: os.setuid(0); print('root again')\n"
            "except PermissionError: print('for good')",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    assert done.stdout.split("\n")[:2] == ["10162 10162 10162 []", "for good"]


def test_the_image_binds_as_root_only_when_told_to() -> None:
    """The unprivileged user is the image's; root is an option of the run, with a user to become."""
    image = package.packaging_file("Dockerfile").decode()
    assert "\nUSER 10162\n" in image
    before = os.getuid()
    service.drop_privileges("")  # no user to become: nothing changes
    assert os.getuid() == before

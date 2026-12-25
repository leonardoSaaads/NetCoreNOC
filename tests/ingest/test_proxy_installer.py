"""ADR #562 — one command installs the proxy, and nothing it should not.

The installer is served by the appliance and by the repository alike, so it is run here against
the files the appliance serves, with a `docker` that only writes down what it was asked:

* the token goes in on standard input — never in an argument, which every user of the host reads —
  and anything that is not one is refused before a download;
* the container keeps its hardening; it is root for the trap port alone, and told whom to become;
* what is downloaded is checked, and running it again keeps the settings the host has.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)
from cryptography.x509.oid import NameOID

from netcorenoc.api.web import own_certificate, proxy_download
from netcorenoc.proxy import package

INSTALLER = Path(package.__file__).with_name("install_proxy.sh")
TOKEN = "ncp_" + "A" * 43
STUB = """#!/bin/sh
printf '%s\\n' "$*" >> "$DOCKER_LOG"
case "$1 $2" in
  "info -f") echo "json-file"; exit 0 ;;
  "container inspect") [ -f "$DOCKER_ENV" ] || exit 1; cat "$DOCKER_ENV" ;;
  "run --rm")
    case "$*" in *"test -s"*) [ -f "$DOCKER_ENV" ]; exit ;; esac
    { echo "--- stdin of a run"; cat; } >> "$DOCKER_STDIN" ;;
esac
exit 0
"""


class _Appliance(BaseHTTPRequestHandler):
    damaged = False

    def do_GET(self) -> None:
        data = proxy_download.body(self.path.removeprefix("/proxy/"))
        if self.damaged and self.path.endswith(".pyz"):
            data += b"x"
        self.send_response(200)
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args: Any) -> None:
        pass


@pytest.fixture
def server() -> Iterator[str]:
    httpd = HTTPServer(("127.0.0.1", 0), _Appliance)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    _Appliance.damaged = False
    httpd.shutdown()
    httpd.server_close()


class Host:
    """A host whose `docker` writes down what it is asked."""

    def __init__(self, path: Path) -> None:
        self.path = path
        stub = path / "bin" / "docker"
        stub.parent.mkdir()
        stub.write_text(STUB)
        stub.chmod(0o755)
        self.log, self.stdin, self.env = path / "log", path / "stdin", path / "env"

    def install(self, *args: str, token: str = "") -> subprocess.CompletedProcess[str]:
        """As the page's command does: the script on standard input."""
        env = {
            **os.environ,
            "PATH": f"{self.path / 'bin'}{os.pathsep}{os.environ['PATH']}",
            "DOCKER_LOG": str(self.log),
            "DOCKER_STDIN": str(self.stdin),
            "DOCKER_ENV": str(self.env),
            **({"NETCORENOC_PROXY_TOKEN": token} if token else {}),
        }
        return subprocess.run(
            ["sh", "-s", "--", *args],
            input=INSTALLER.read_text(),
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
            start_new_session=True,  # no terminal: what is missing must be said, not asked for
        )

    def runs(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []


@pytest.fixture
def host(tmp_path: Path) -> Host:
    return Host(tmp_path)


def test_the_installer_is_linted_and_runs_nothing_when_cut_short() -> None:
    found = shutil.which("shellcheck") or str(Path(sys.executable).with_name("shellcheck"))
    done = subprocess.run([found, "-s", "sh", str(INSTALLER)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout
    lines = INSTALLER.read_text().rstrip().splitlines()
    assert lines[-1] == 'main "$@"'
    cut = "\n".join(lines[:-1])
    assert subprocess.run(["sh", "-s", "--"], input=cut, text=True, timeout=30).returncode == 0
    assert "leonardoSaaads/NetCoreNOC/main/src/netcorenoc/proxy/install_proxy.sh" in lines[3]


def test_one_command_installs_the_container_and_never_shows_its_token(
    host: Host, server: str
) -> None:
    done = host.install("--docker", "--server", server, token=TOKEN)
    assert done.returncode == 0, done.stderr
    assert "Installed." in done.stdout and "UDP 162" in done.stdout
    asked = "\n".join(host.runs())
    assert TOKEN not in asked + done.stdout + done.stderr
    assert TOKEN in host.stdin.read_text(), "the token goes in on standard input"
    start = next(line for line in host.runs() if line.startswith("run -d"))
    for flag in (
        "--read-only",
        "--cap-drop ALL",
        "--security-opt no-new-privileges",
        "--network host",
        "--restart unless-stopped",
        f"-e NETCORENOC_PROXY_SERVER={server}",
        "-e NETCORENOC_PROXY_LISTEN=0.0.0.0:162",
        "--user 0 -e NETCORENOC_PROXY_RUN_AS=10162 --cap-add NET_BIND_SERVICE",
    ):
        assert flag in start, flag
    assert f"PROXY_SHA256={package.sha256()}" in asked


def test_a_port_above_1024_needs_no_root_at_all(host: Host, server: str) -> None:
    done = host.install("--docker", "--server", server, "--listen", "0.0.0.0:1162", token=TOKEN)
    assert done.returncode == 0, done.stderr
    start = next(line for line in host.runs() if line.startswith("run -d"))
    assert "--cap-add" not in start and "--user" not in start


def test_what_is_wrong_is_said_before_anything_is_installed(host: Host, server: str) -> None:
    for args, token, words in (
        (("--docker", "--server", server), "ncp_…", "not a broker's token"),
        (("--docker", "--server", "http://noc.example.com"), TOKEN, "must be https://"),
        (("--docker", "--server", "noc.example.com;reboot"), TOKEN, "is not a URL"),
        (("--docker", "--server", server, "--pin", "sha256//x"), TOKEN, "--pin"),
        (("--docker", "--server", server, "--sha256", "0" * 64), TOKEN, "do not install it"),
        (("--docker",), TOKEN, "no terminal to ask on"),
        (("--docker", "--server", server), "", "token is needed"),
        (("--dockr",), "", "unknown option"),
    ):
        done = host.install(*args, token=token)
        assert done.returncode != 0 and words in done.stderr, (args, done.stderr)
        assert not any(line.startswith("run -d") for line in host.runs()), args


def test_a_changed_download_is_refused(host: Host, server: str) -> None:
    _Appliance.damaged = True
    done = host.install("--docker", "--server", server, token=TOKEN)
    assert done.returncode != 0 and "netcorenoc-proxy.pyz is damaged" in done.stderr
    assert not any(line.startswith("build") for line in host.runs())


def test_running_it_again_needs_nothing_typed_again(host: Host, server: str) -> None:
    host.env.write_text(f"NETCORENOC_PROXY_SERVER={server}\nNETCORENOC_PROXY_LISTEN=0.0.0.0:1162\n")
    done = host.install("--docker")
    assert done.returncode == 0, done.stderr
    start = next(line for line in host.runs() if line.startswith("run -d"))
    assert server in start and "0.0.0.0:1162" in start
    assert not host.stdin.exists(), "the token the volume holds is left alone"


def _certificate(issuer: str, path: Path) -> x509.Certificate:
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.datetime.now(datetime.UTC)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "noc.lab")])
    by = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, issuer)])
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(by)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now)
        .not_valid_after(now + datetime.timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    path.write_bytes(
        certificate.public_bytes(Encoding.PEM)
        + key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    )
    return certificate


def test_the_appliance_publishes_only_the_certificate_it_signed_itself(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "tls.pem"
    monkeypatch.setenv("NETCORENOC_TLS_CERT", str(file))
    monkeypatch.setenv("NETCORENOC_TLS_KEY", str(file))
    certificate = _certificate("noc.lab", file)
    key = certificate.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    pin = "sha256//" + base64.b64encode(hashlib.sha256(key).digest()).decode()
    text = own_certificate.pem().decode()
    assert text.startswith(f"# {pin}\n-----BEGIN CERTIFICATE-----")
    assert "PRIVATE KEY" not in text, "the file may hold the key beside the certificate"
    _certificate("Some Authority", file)
    assert b"BEGIN" not in own_certificate.pem(), "a pin on it would break at its renewal"
    file.unlink()
    assert b"BEGIN" not in own_certificate.pem()
    monkeypatch.delenv("NETCORENOC_TLS_CERT")
    monkeypatch.delenv("NETCORENOC_TLS_KEY")
    assert json.dumps(own_certificate.pem().decode()).startswith('"# This appliance does not')

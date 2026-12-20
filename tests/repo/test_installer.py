"""The installer (ADR #547): install.sh fetches and checks a version, deploy/install runs it.

Linted with shellcheck, and every mode run in --dry-run with --yes: the plan it prints and the
files it would write, with nothing on this host changed and no secret ever printed.
"""

from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
INSTALLER = ROOT / "deploy" / "install" / "netcorenoc-install"
BOOTSTRAP = ROOT / "install.sh"
SECRET = "do-not-print-this-secret"


def _shellcheck() -> str:
    found = shutil.which("shellcheck") or str(Path(sys.executable).with_name("shellcheck"))
    if not Path(found).exists():
        pytest.fail("shellcheck is needed (pip install -e .[dev] installs shellcheck-py)")
    return found


def test_the_installer_and_its_bootstrap_pass_shellcheck() -> None:
    check = _shellcheck()
    done = subprocess.run(
        [check, "-x", "-s", "bash", INSTALLER.name],
        cwd=INSTALLER.parent,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout
    done = subprocess.run([check, "-s", "sh", str(BOOTSTRAP)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout


def _dry(tmp_path: Path, *args: str, path: Path | None = None) -> str:
    secret = tmp_path / "secret"
    secret.write_text(SECRET)
    flags = {"@": str(secret)}
    argv = [flags.get(a, a) for a in args]
    env = {k: v for k, v in os.environ.items() if k not in ("KUBECONFIG",)}
    if path is not None:  # commands found first, in place of this host's
        env["PATH"] = f"{path}{os.pathsep}{env.get('PATH', '')}"
    done = subprocess.run(
        [
            "bash",
            str(INSTALLER),
            "--dry-run",
            "--yes",
            "--state-dir",
            str(tmp_path / "state"),
            *argv,
        ],
        capture_output=True,
        text=True,
        env=env,
        stdin=subprocess.DEVNULL,
        timeout=60,
    )
    out = done.stdout + done.stderr
    assert done.returncode == 0, out
    assert SECRET not in out
    assert not (tmp_path / "state").exists()  # a dry run writes nothing
    return out


def test_compose_on_the_lan_makes_its_own_certificate(tmp_path: Path) -> None:
    out = _dry(tmp_path, "--mode", "compose", "--hostname", "noc.lan")
    assert "NETCORENOC_TLS_CERT=/run/tls/tls.crt" in out
    assert "openssl req -x509" in out and "subjectAltName=DNS:noc.lan" in out
    # The project's own file and the installer's override, from any working directory.
    assert re.search(
        r"docker compose --project-directory \S+ -f \S+/docker-compose\.yml"
        r" -f \S+/docker-compose\.override\.yml up -d --build --wait",
        out,
    ), out


def test_compose_with_supabase_s3_and_a_cloudflare_tunnel(tmp_path: Path) -> None:
    url = "postgresql://postgres.ref@aws-0-sa-east-1.pooler.supabase.com:5432/postgres?sslmode=require"
    out = _dry(
        tmp_path, "--mode", "compose", "--db", "managed", "--db-url", url,
        "--db-password-file", "@", "--exposure", "tunnel", "--hostname", "noc.example.com",
        "--cf-tunnel-token-file", "@",
    )  # fmt: skip
    assert f"NETCORENOC_DATABASE_URL={url}" in out
    assert "secrets: [db_password]" in out and "cloudflared:" in out
    assert '"127.0.0.1:8080:8080"' in out  # only the tunnel reaches the console
    assert "up -d --build --no-deps netcorenoc cloudflared" in out


def test_a_database_url_with_its_password_is_refused(tmp_path: Path) -> None:
    done = subprocess.run(
        ["bash", str(INSTALLER), "--dry-run", "--yes", "--mode", "compose", "--db", "managed",
         "--db-url", "postgresql://u:hunter2@db:5432/x"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60,
    )  # fmt: skip
    assert done.returncode != 0 and "holds a password" in done.stderr


def test_kubernetes_with_r2_backups_and_cloudflare_dns(tmp_path: Path) -> None:
    out = _dry(
        tmp_path, "--mode", "kubernetes", "--backup", "s3", "--s3-bucket", "noc-backups",
        "--s3-endpoint", "https://acct.r2.cloudflarestorage.com", "--s3-key-id-file", "@",
        "--s3-secret-file", "@", "--exposure", "cloudflare", "--hostname", "noc.example.com",
        "--email", "ops@example.com", "--allowed", "203.0.113.0/24", "--cf-api-token-file", "@",
    )  # fmt: skip
    assert "kubectl apply --server-side --force-conflicts -f" in out  # Envoy Gateway's CRDs
    assert "cloudflare:" in out and "apiTokenSecretRef" in out
    assert 'destinationPath: "s3://noc-backups/netcorenoc/"' in out
    assert 'serverSideEncryption: ""' in out
    assert "allowedCIDRs: [203.0.113.0/24]" in out
    assert "helm upgrade --install netcorenoc" in out


def test_k3s_switches_off_traefik_and_its_gateway_crds_and_takes_the_proxy(tmp_path: Path) -> None:
    out = _dry(
        tmp_path, "--mode", "k3s", "--exposure", "letsencrypt", "--hostname", "noc.example.com",
        "--email", "ops@example.com", "--allowed", "0.0.0.0/0",
    )  # fmt: skip
    assert "--disable=traefik" in out and "--disable=gateway-api-crd" in out
    assert "linux-amd64.tar.gz.sha256sum" in out or "linux-arm64.tar.gz.sha256sum" in out
    assert "http01:" in out and "sectionName: http" in out and "httpRedirect: true" in out
    assert "type: ClusterIP" in out  # traps come through the broker proxy, addresses kept
    assert "instances: 1" in out and "replicas: 1" in out
    assert "kind: Namespace" in out and "pod-security.kubernetes.io/enforce=restricted" in out


def _node(tmp_path: Path, allocatable: str) -> Path:
    """A kubectl that answers only for the node's allocatable CPU and memory."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    kubectl = bin_ / "kubectl"
    answer = f'case "$*" in *allocatable*) echo "{allocatable}" ;; *) exit 1 ;; esac'
    kubectl.write_text(f"#!/bin/sh\n{answer}\n")
    kubectl.chmod(0o755)
    return bin_


def test_k3s_on_a_small_node_is_sized_to_what_it_allocates(tmp_path: Path) -> None:
    """ADR #553: 2 vCPUs and 4 GiB (a lab VM) left the appliance Pending ("Insufficient cpu"): it
    asked for 2 CPUs, the database for 1 and 2 GiB, two Envoy proxies for 512 MiB each."""
    node = _node(tmp_path, "2 3890216Ki")
    out = _dry(tmp_path, "--mode", "k3s", "--hostname", "noc.lan", path=node)
    assert "Sized for this node (2.0 CPUs and 3.7 GiB)" in out
    assert "resources: {cpu: 500m, memory: 1Gi}" in out  # the database
    assert "resources: {cpu: 500m, memory: 768Mi}" in out  # the appliance
    assert "proxyReplicas: 1" in out and "requests: {cpu: 100m, memory: 128Mi}" in out


def test_k3s_on_a_larger_node_keeps_the_chart_s_figures(tmp_path: Path) -> None:
    node = _node(tmp_path, "8 16303108Ki")
    out = _dry(tmp_path, "--mode", "k3s", "--hostname", "noc.lan", path=node)
    assert "Sized for this node" not in out and "768Mi" not in out
    assert "proxyReplicas: 1" in out  # one node: one Envoy proxy, whatever its size


def test_a_step_that_fails_is_named_by_its_line_and_its_command(tmp_path: Path) -> None:
    """ADR #553: the trap said "stopped at line 13 (exit 0)": sys::run's own line, and the status
    of `trap - ERR`. It names the caller's line, the command and its own exit status."""
    lib = INSTALLER.parent / "lib"
    script = tmp_path / "steps.sh"
    script.write_text(
        "set -Eeuo pipefail\n"
        f". {lib}/ui.sh\n"
        f". {lib}/sys.sh\n"
        "trap 'sys::stopped $? \"$BASH_COMMAND\"' ERR\n"
        "step() { sys::run sh -c 'exit 3'; }\n"
        "step\n"
    )
    done = subprocess.run(["bash", str(script)], capture_output=True, text=True, timeout=30)
    assert done.returncode == 1
    assert "stopped at steps.sh:5 (exit 3): sh -c exit\\ 3" in done.stderr, done.stderr
    assert "run the" in done.stderr and "installer again" in done.stderr


def test_the_key_files_are_keys_the_appliance_takes(tmp_path: Path) -> None:
    """ADR #553: the installer wrote 44 letters and digits (sys::random), no base64 the vault
    takes: the appliance stopped at "key 1 is not a base64 secret key" on every k3s install."""
    done = _lib("for i in 1 2 3 4 5 6 7 8; do sys::key; done")
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert len(lines) == 8 and len(set(lines)) == 8
    for line in lines:  # as src/netcorenoc/crosscutting/vault.py parses a key file's line
        assert len(base64.b64decode(line, validate=True)) == 32


def test_only_the_keys_an_earlier_installer_made_wrong_are_replaced(tmp_path: Path) -> None:
    """A Secret netcorenoc-keys of letters and digits only was made by the earlier installer and
    never let the appliance start: made again. A key the appliance takes, and anything else, is
    kept: it may be what reads the data."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    kubectl = bin_ / "kubectl"
    kubectl.write_text('#!/bin/sh\nprintf %s "$KEYS"\n')
    kubectl.chmod(0o755)
    old = base64.b64encode(b"A" * 41).decode()  # sys::random 32 44's shape
    good = base64.b64encode(base64.b64encode(os.urandom(32)) + b"\n").decode()
    for keys, refused in ((old, True), (good, False), ("", False)):
        path = f"{bin_}{os.pathsep}{os.environ['PATH']}"
        done = _lib("k8s::_keys_refused noc", KEYS=keys, PATH=path)
        assert (done.returncode == 0) is refused, (keys, done.stderr)


def test_nothing_is_piped_into_a_command_the_dry_run_only_prints() -> None:
    """Under --dry-run `sys::run` prints its command and reads nothing, so a command piped into it
    could die of SIGPIPE before writing — `pipefail` then stopped the installer at random, under
    load (the k3s dry run, found by the suite). A manifest is written, then applied."""
    for script in (INSTALLER, *INSTALLER.parent.glob("lib/*.sh")):
        for number, line in enumerate(script.read_text().splitlines(), 1):
            assert not re.search(r"\|\s*sys::run\b", line), f"{script.name}:{number}: {line}"


def test_the_proxy_comes_from_the_appliance_with_its_token_in_a_file(tmp_path: Path) -> None:
    out = _dry(
        tmp_path, "--mode", "proxy", "--server", "noc.example.com", "--proxy-token-file", "@"
    )
    assert "https://noc.example.com/proxy/install.sh" in out
    assert "--token-file" in out


def test_a_secret_is_never_a_flag_value(tmp_path: Path) -> None:
    done = subprocess.run(
        ["bash", str(INSTALLER), "--dry-run", "--yes", "--mode", "compose", "--db-password", "x"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60,
    )  # fmt: skip
    assert done.returncode != 0 and "unknown option --db-password" in done.stderr


def _lib(snippet: str, **env: str) -> subprocess.CompletedProcess[str]:
    """``snippet`` run with the installer's modules loaded, as the installer loads them."""
    libs = " ".join(f". {p};" for p in sorted((INSTALLER.parent / "lib").glob("*.sh")))
    return subprocess.run(
        ["bash", "-c", f"set -euo pipefail; declare -A CFG=(); {libs} {snippet}"],
        capture_output=True, text=True, timeout=30, env={**os.environ, **env},
    )  # fmt: skip


def test_the_proxys_address_is_taken_as_the_proxy_takes_it() -> None:
    """ADR #552: "http://127.0.0.1:8080" became "https://http://127.0.0.1:8080"."""
    cases = {
        "http://127.0.0.1:8080": "http://127.0.0.1:8080",  # this host: http allowed
        "noc.example.com/": "https://noc.example.com",
        "https://noc.example.com:8443": "https://noc.example.com:8443",
        "2001:db8::10": "https://[2001:db8::10]",
        "http://10.0.0.5:8443": "",  # the token would travel in clear
        "https://http://127.0.0.1:8080": "",
        "ftp://noc.example.com": "",
    }
    for typed, taken in cases.items():
        done = _lib(f"proxy::url {typed!r}")
        assert done.returncode == 0 and done.stdout == taken, (typed, done.stdout, done.stderr)


def test_a_mode_that_changes_the_host_becomes_root_before_its_next_question(
    tmp_path: Path,
) -> None:
    """ADR #552: the owner's `sudo curl … | sh` ran the installer as themselves; it asked every
    question and only then said "needs root". Now, right after the mode, it starts again through
    sudo with the mode chosen — and a cluster's mode stays the user's (their kubeconfig)."""
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "id").write_text('#!/bin/sh\n[ "$1" = -u ] && echo 1000 || exec /usr/bin/id "$@"\n')
    (fake / "sudo").write_text('#!/bin/sh\necho "SUDO $*"\n')
    for tool in fake.iterdir():
        tool.chmod(0o755)
    env = {**os.environ, "PATH": f"{fake}:{os.environ['PATH']}"}
    run = [
        "bash", str(INSTALLER), "--yes", "--state-dir", str(tmp_path / "state"), "--mode",
    ]  # fmt: skip
    done = subprocess.run(
        [*run, "k3s", "--hostname", "noc.lan"], capture_output=True, text=True, env=env,
        stdin=subprocess.DEVNULL, timeout=60,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    assert f"SUDO bash {INSTALLER} --mode k3s" in done.stdout, done.stdout
    assert "--hostname noc.lan" in done.stdout, "the flags given go along"
    assert "curl -fsSL …/install.sh | sudo sh" in done.stdout
    assert "The plan" not in done.stdout, "nothing more is asked as the user"
    cluster = subprocess.run(
        [*run, "kubernetes", "--dry-run"], capture_output=True, text=True, env=env,
        stdin=subprocess.DEVNULL, timeout=60,
    )  # fmt: skip
    assert "SUDO" not in cluster.stdout


def test_the_host_check_names_what_nixos_lacks_in_its_own_terms(tmp_path: Path) -> None:
    release = tmp_path / "os-release"
    release.write_text('ID=nixos\nNAME=NixOS\nPRETTY_NAME="NixOS 26.05"\nVERSION_ID=26.05\n')
    done = _lib(
        "host::detect; CFG[mode]=proxy; host::preflight || true; printf '%s\\n' \"$OS_FAMILY\"",
        HOST_OS_RELEASE=str(release), CHECK_ONLY="1",
    )  # fmt: skip
    out = done.stdout + done.stderr
    assert done.stdout.strip().endswith("nixos"), out
    assert "NixOS keeps read-only" in out and "Run it in Docker" in out
    assert "sudo apt" not in out and "dnf" not in out, "never another distribution's command"
    for family, fix in (("rhel", "dnf install"), ("alpine", "apk add"), ("arch", "pacman -S")):
        hint = _lib(f"OS_FAMILY={family}; host::fix python3")
        assert fix in hint.stdout, (family, hint.stdout)


def test_a_missing_buildx_is_said_with_its_package_here() -> None:
    """ADR #553: Ubuntu's docker.io has no buildx, and every build said "the legacy builder is
    deprecated". The host check says so first, with this distribution's package."""
    for family, fix in (
        ("debian", "sudo apt install docker-buildx"),
        ("alpine", "apk add docker-cli-buildx"),
        ("rhel", "sudo dnf install docker-buildx-plugin"),
    ):
        hint = _lib(f"OS_FAMILY={family}; host::fix docker-buildx")
        assert hint.stdout == fix, (family, hint.stdout)


def test_the_installer_folder_holds_only_text() -> None:
    """A wheel of shellcheck was committed in deploy/install by mistake (2 MB in every install's
    download, ADR #552): nothing in the installer's folder is a binary."""
    for path in INSTALLER.parent.rglob("*"):
        if path.is_file():
            path.read_text(encoding="utf-8")  # raises on a binary

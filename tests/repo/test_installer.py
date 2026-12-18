"""The installer (ADR #547): install.sh fetches and checks a version, deploy/install runs it.

Linted with shellcheck, and every mode run in --dry-run with --yes: the plan it prints and the
files it would write, with nothing on this host changed and no secret ever printed.
"""

from __future__ import annotations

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


def _dry(tmp_path: Path, *args: str) -> str:
    secret = tmp_path / "secret"
    secret.write_text(SECRET)
    flags = {"@": str(secret)}
    argv = [flags.get(a, a) for a in args]
    env = {k: v for k, v in os.environ.items() if k not in ("KUBECONFIG",)}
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

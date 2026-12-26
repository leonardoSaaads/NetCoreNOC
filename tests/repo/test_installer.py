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
CTL = ROOT / "deploy" / "install" / "netcorenoc-ctl"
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
        [check, "-x", "-s", "bash", INSTALLER.name, CTL.name],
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
    scratch = tmp_path / "scratch"
    scratch.mkdir(exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k not in ("KUBECONFIG",)}
    env["TMPDIR"] = str(scratch)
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
    assert list(scratch.iterdir()) == []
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
    assert out.count("logging: {driver: local") == 1, "the tunnel rotates its log (ADR #554)"


def test_a_database_url_with_its_password_is_refused(tmp_path: Path) -> None:
    done = subprocess.run(
        ["bash", str(INSTALLER), "--dry-run", "--yes", "--mode", "compose", "--db", "managed",
         "--db-url", "postgresql://u:hunter2@db:5432/x"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60,
    )  # fmt: skip
    assert done.returncode != 0 and "holds a password" in done.stderr


SUPABASE = "postgresql://postgres.ref@aws-0-x.pooler.supabase.com:5432/postgres"


def test_kubernetes_with_a_managed_database_runs_as_a_role_of_its_own(tmp_path: Path) -> None:
    """ADR #576: this never installed — the chart stopped at a CA nobody was asked for, and the
    appliance would have run as the owner. CI's chart job renders what is written here."""
    asked = ("--mode", "k3s", "--db", "managed", "--db-url", SUPABASE, "--db-password-file", "@",
             "--hostname", "noc.lan")  # fmt: skip
    out = _dry(tmp_path, *asked)
    app = SUPABASE.replace("postgres.ref@", "netcorenoc_app.ref@")
    assert f'    url: "{app}?sslmode=require"' in out, "never in clear text"
    assert f'    ownerUrl: "{SUPABASE}?sslmode=require"' in out
    assert "passwordSecret: {name: netcorenoc-db-runtime, key: password}" in out
    assert "ownerPasswordSecret: {name: netcorenoc-db, key: password}" in out
    assert "caSecret" not in out and "the database's identity is not checked" in out
    ca = tmp_path / "ca.pem"
    ca.write_text("-----BEGIN CERTIFICATE-----\n")
    out = _dry(tmp_path, *asked, "--db-ca-file", str(ca))
    verified = "sslmode=verify-full&sslrootcert=/run/netcorenoc-db/ca.crt"
    assert out.count(verified) == 2 and "caSecret: {name: netcorenoc-db-ca, key: ca.crt}" in out
    assert "secret generic netcorenoc-db-ca" in out and "identity is not checked" not in out
    # An owner that is not `postgres` keeps the project the pooler reads after the dot.
    out = _dry(tmp_path, *[a.replace("postgres.ref", "noc_owner.ref") for a in asked])
    assert f'    url: "{app}?sslmode=require"' in out


@pytest.mark.parametrize(
    ("asked", "user", "ca", "expected"),
    [
        ("postgres://u@h/d", "", "", "postgres://u@h/d?sslmode=require"),
        ("postgresql://u@h/d?sslmode=disable&a=1", "", "", "postgresql://u@h/d?sslmode=disable&a=1"),
        ("postgresql://u@h:5/d?a=1&sslmode=require&b=2", "app", "/ca",
         "postgresql://app@h:5/d?a=1&b=2&sslmode=verify-full&sslrootcert=/ca"),
    ],
)  # fmt: skip
def test_the_database_url_always_asks_for_tls(
    asked: str, user: str, ca: str, expected: str
) -> None:
    out = _lib(f"CFG=([db_url]='{asked}'); db::url '{user}' '{ca}'").stdout
    assert out.strip().splitlines()[-1] == expected


@pytest.mark.parametrize(
    ("flags", "refusal"),
    [
        (("--db-url", SUPABASE.replace("5432", "6543")), "transaction pooler"),
        (("--db-url", "postgresql://db.example/noc"), "names no user"),
        (("--db-url", SUPABASE.replace("postgres.ref", "netcorenoc_app.ref")), "is the owner's"),
        (("--db-url", SUPABASE, "--db-ca-file", "/nowhere"), "not a readable file"),
        (("--db-url", SUPABASE, "--db-ca-file", str(INSTALLER)), "not a PEM certificate"),
    ],
)
def test_a_managed_database_that_could_not_work_is_refused(
    tmp_path: Path, flags: tuple[str, ...], refusal: str
) -> None:
    secret = tmp_path / "secret"
    secret.write_text(SECRET)
    done = subprocess.run(
        ["bash", str(INSTALLER), "--dry-run", "--yes", "--mode", "k3s", "--db", "managed",
         "--state-dir", str(tmp_path / "state"), "--hostname", "noc.lan",
         "--db-password-file", str(secret), *flags],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60,
    )  # fmt: skip
    assert done.returncode != 0 and refusal in done.stderr, done.stderr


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
    # ADR #557: k3s's flags are a drop-in the same on every server; the first starts a cluster.
    assert "+ write /etc/rancher/k3s/config.yaml.d/50-netcorenoc.yaml (mode 0600)" in out
    assert "disable+:\n    |   - traefik\n    |   - gateway-api-crd" in out
    assert "| cluster-init: true" in out and "| embedded-registry: true" in out
    assert "| mirrors:\n    |   netcorenoc.invalid:" in out
    assert "| disable-default-registry-endpoint: true" in out
    assert "INSTALL_K3S_EXEC=server" in out
    assert "netcorenoc.invalid/netcorenoc:" in out and "io.cri-containerd.pinned=pinned" in out
    assert "linux-amd64.tar.gz.sha256sum" in out or "linux-arm64.tar.gz.sha256sum" in out
    assert "http01:" in out and "sectionName: http" in out and "httpRedirect: true" in out
    assert "type: ClusterIP" in out  # traps come through the broker proxy, addresses kept
    assert "instances: 1" in out and "replicas: 1" in out
    assert "kind: Namespace" in out and "pod-security.kubernetes.io/enforce=restricted" in out


def test_another_server_joins_with_its_token_from_a_file_and_installs_no_release(
    tmp_path: Path,
) -> None:
    """ADR #557: `--join` asks for the token alone, writes it 0600 and never prints it, joins the
    first server's cluster with the same `disable`, and installs no chart: the release is the
    first server's, spread over this one by `netcorenoc nodes add` there."""
    token = tmp_path / "token"
    token.write_text(SECRET + "\n")
    out = _dry(tmp_path, "--mode", "k3s", "--join", "10.77.0.11", "--join-token-file", str(token))
    assert "+ write /etc/rancher/k3s/netcorenoc-join.token (mode 0600)" in out
    assert "| server: https://10.77.0.11:6443" in out
    assert "| token-file: /etc/rancher/k3s/netcorenoc-join.token" in out
    assert "cluster-init" not in out and "| embedded-registry: true" in out
    assert "disable+:\n    |   - traefik\n    |   - gateway-api-crd" in out
    assert "helm upgrade" not in out and "docker build" not in out and "kind: Namespace" not in out
    assert SECRET not in out
    refused = subprocess.run(
        ["bash", str(INSTALLER), "--dry-run", "--yes", "--mode", "compose", "--join", "10.77.0.11"],
        capture_output=True, text=True, timeout=60, env={**os.environ, "NETCORENOC_DEBUG": ""},
    )  # fmt: skip
    assert refused.returncode != 0 and "--join is for --mode k3s" in refused.stderr


def test_the_servers_network_is_what_the_firewall_trusts() -> None:
    """VXLAN opens a node's pod network to whoever reaches UDP 8472: trusted is the servers' own
    subnet, never the world (docs.k3s.io, Inbound Rules)."""
    done = _lib(
        "sys::network 10.77.0.11/24; sys::network 192.168.7.130/25; sys::network 10.1.2.3/32; "
        "sys::network 10.1.2.3/8; sys::network bad/24 || echo refused"
    )
    assert done.stdout.split() == [
        "10.77.0.0/24", "192.168.7.128/25", "10.1.2.3/32", "10.0.0.0/8", "refused",
    ]  # fmt: skip


def test_nodes_add_prints_the_join_and_needs_the_first_server(tmp_path: Path) -> None:
    conf = "MODE=k3s\nNAMESPACE=noc\nSOURCE=/opt/netcorenoc\nURL=https://noc.lan/\nTLS=internal\n"
    env = _fake(tmp_path, "kubectl", 'echo "kubectl $*"\n')
    listed = _ctl(tmp_path, conf, "nodes", KUBECONFIG="/dev/null", **env)
    assert listed.returncode == 0 and "→ kubectl get nodes -o wide" in listed.stderr
    # Not a k3s server here (no token readable): said, and nothing printed or waited for.
    added = _ctl(tmp_path, conf, "nodes", "add", KUBECONFIG="/dev/null", **env)
    assert (
        added.returncode == 1
        and "run `sudo netcorenoc nodes add` on the first server" in added.stderr
    )
    joined = _ctl(
        tmp_path, conf + "JOINED=10.77.0.11\n", "reconfigure", KUBECONFIG="/dev/null", **env
    )
    assert joined.returncode == 1 and "run it on the first server" in joined.stderr
    other = _ctl(tmp_path, conf.replace("MODE=k3s", "MODE=kubernetes"), "nodes", "add", **env)
    assert other.returncode == 0 and "kubeadm token create --print-join-command" in other.stdout


def test_a_rerun_keeps_the_secrets_it_finds_and_asks_for_none_again() -> None:
    """`netcorenoc reconfigure` and `nodes add` run the installer again with --yes: a Secret that
    is there is kept, one given anew by its --*-file flag is replaced."""
    done = _lib(
        'kubectl() { [ "$*" = "-n noc get secret there" ]; }; CFG=([namespace]=noc); '
        "k8s::_fresh there s3_secret_file && echo make || echo keep; "
        "k8s::_fresh absent s3_secret_file && echo make || echo keep; "
        "CFG[s3_secret_file]=/f; DRY_RUN=1 k8s::_fresh there s3_secret_file && echo make"
    )
    assert done.stdout.split() == ["keep", "make", "make"], done.stderr


def _cluster(
    tmp_path: Path,
    nodes: list[str],
    pods: list[str] | None = None,
    excluded: str = "",
    coredns: int = 2,
) -> Path:
    """A kubectl that answers only k8s::_shape's queries: the nodes (name|cpu|memory|
    unschedulable|taint effects|Ready), the pods (node|namespace|phase|cpu,memory;…), the nodes
    labelled exclude-from-external-load-balancers (name|taint effects) and CoreDNS's replicas."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (tmp_path / "nodes").write_text("".join(f"{n}\n" for n in nodes))
    (tmp_path / "pods").write_text("".join(f"{p}\n" for p in pods or []))
    (tmp_path / "excluded").write_text(excluded)
    kubectl = bin_ / "kubectl"
    kubectl.write_text(
        "#!/bin/sh\n"
        f'case "$*" in *exclude-from-external*) cat {tmp_path / "excluded"} ;;'
        f' "get nodes"*) cat {tmp_path / "nodes"} ;; "get pods -A"*) cat {tmp_path / "pods"} ;;'
        f" *'deployment coredns'*) echo {coredns} ;;"
        " *) exit 1 ;; esac\n"
    )
    kubectl.chmod(0o755)
    return bin_


def test_k3s_on_a_small_node_is_sized_to_what_it_allocates(tmp_path: Path) -> None:
    """ADR #553: 2 vCPUs and 4 GiB (a lab VM) left the appliance Pending ("Insufficient cpu"): it
    asked for 2 CPUs, the database for 1 and 2 GiB, two Envoy proxies for 512 MiB each."""
    node = _cluster(tmp_path, ["k3s|2|3890216Ki|||True"])
    out = _dry(tmp_path, "--mode", "k3s", "--hostname", "noc.lan", path=node)
    assert "Sized for 2.0 CPUs and 3.7 GiB free" in out
    assert "resources: {cpu: 500m, memory: 1Gi}" in out  # the database
    assert "resources: {cpu: 500m, memory: 768Mi}" in out  # the appliance
    assert "proxyReplicas: 1" in out and "requests: {cpu: 100m, memory: 128Mi}" in out
    assert "instances: 1" in out and "replicas: 1" in out


def test_k3s_on_a_larger_node_keeps_the_chart_s_figures(tmp_path: Path) -> None:
    node = _cluster(tmp_path, ["k3s|8|16303108Ki|||True"])
    out = _dry(tmp_path, "--mode", "k3s", "--hostname", "noc.lan", path=node)
    assert "Sized for" not in out and "768Mi" not in out
    assert "proxyReplicas: 1" in out  # one node: one Envoy proxy, whatever its size


def test_two_kubernetes_nodes_get_two_of_each_and_a_database_that_keeps_writing(
    tmp_path: Path,
) -> None:
    """ADR #555, the two-node drill: the chart's three instances left one Pending, its 2 CPUs for
    the appliance did not fit next to a kubeadm control plane, and `required` durability would
    stop every write while one node is down. The release's own pods do not count (a rerun)."""
    control_plane = "cp|kube-system|Running|250m,;200m,;100m,;100m,100Mi;250m,;100m,70Mi;"
    cluster = _cluster(
        tmp_path,
        ["cp|3900m|6933544Ki|||True", "worker|3900m|6933544Ki|||True"],
        [control_plane, "worker|netcorenoc|Running|2,1Gi;", "worker|kube-system|Succeeded|4,4Gi;"],
        excluded="cp|\n",  # kubeadm's label, left on an untainted control plane
    )
    out = _dry(tmp_path, "--mode", "kubernetes", "--hostname", "noc.lan", "--backup", "local",
               path=cluster)  # fmt: skip
    assert "instances: 2" in out and "dataDurability: preferred" in out
    assert "replicas: 1" not in out and "proxyReplicas" not in out  # two of each, one per node
    assert "Sized for 2.9 CPUs and 6.4 GiB free (the smallest of 2 nodes): the appliance" in out
    assert "resources: {cpu: 500m, memory: 768Mi}" in out
    assert "warning: two nodes" in out and "docs/install.md#two-nodes" in out
    # The drill: the operators' one pod each, lost with its node, held the database's failover
    # for six minutes; with two nodes each runs two, on two nodes where it can.
    assert out.count("kubectl apply --server-side --force-conflicts -k") == 1  # Envoy Gateway
    assert re.search(r"kubectl apply --server-side -k \S+/cnpg\n", out), out
    assert "target: {kind: Deployment, name: cnpg-controller-manager}" in out
    assert "{op: add, path: /spec/replicas, value: 2}" in out
    assert "labelSelector: {matchLabels: {app.kubernetes.io/name: cloudnative-pg}}" in out
    # The drill: with the leader on that node no trap arrived (MetalLB honours the label).
    assert "cp: takes workloads but is excluded from load balancers" in out
    assert "kubectl label node cp node.kubernetes.io/exclude-from-external-load-balancers-" in out


def test_one_coredns_on_a_cluster_of_two_nodes_is_said(tmp_path: Path) -> None:
    """ADR #577: with the only CoreDNS on the lost node, no pod finds the database by its name."""
    nodes = ["a|8|16Gi|||True", "b|8|16Gi|||True"]
    scale = "kubectl -n kube-system scale deployment/coredns --replicas=2"
    for coredns, there in ((1, nodes), (2, nodes), (1, nodes[:1])):
        root = tmp_path / f"{coredns}-{len(there)}"
        root.mkdir()
        out = _dry(root, "--mode", "kubernetes", "--hostname", "noc.lan", "--backup", "local",
                   path=_cluster(root, there, coredns=coredns))  # fmt: skip
        assert (scale in out) == (coredns == 1 and len(there) == 2), out


def test_three_workers_keep_the_chart_s_shape_and_a_tainted_control_plane_is_no_node(
    tmp_path: Path,
) -> None:
    cluster = _cluster(
        tmp_path,
        ["cp|4|8Gi||NoSchedule|True"]
        + [f"w{i}|8|16Gi|||True" for i in range(3)]
        + ["cordoned|8|16Gi|true||True", "down|8|16Gi|||False"],
        excluded="cp|NoSchedule\n",  # a tainted control plane takes no workload: nothing to say
    )
    out = _dry(tmp_path, "--mode", "kubernetes", "--hostname", "noc.lan", "--backup", "local",
               path=cluster)  # fmt: skip
    assert "instances:" not in out and "dataDurability" not in out and "replicas: 1" not in out
    assert "Sized for" not in out and "two nodes" not in out and "excluded from" not in out


def test_one_schedulable_kubernetes_node_gets_one_of_each(tmp_path: Path) -> None:
    cluster = _cluster(tmp_path, ["cp|4|8Gi||NoSchedule|True", "w|8|16Gi|||True"])
    out = _dry(tmp_path, "--mode", "kubernetes", "--hostname", "noc.lan", "--backup", "local",
               path=cluster)  # fmt: skip
    assert "instances: 1" in out and "replicas: 1" in out and "proxyReplicas: 1" in out
    assert " -k " not in out and "kustomization" not in out  # one node: one of each operator


@pytest.mark.parametrize(
    ("allocatable", "requests", "free"),
    [
        ("4|8Gi", "250m,128Mi;", "1 3750 8064"),
        ("3900m|6933544Ki", "1,512M;", "1 2900 6282"),
        ("2|2097152Ki", "500m,1G;1,1073741824;", "1 500 70"),
        ("1|1Gi", "2,2Gi;", "1 0 0"),  # more asked than allocatable: nothing left, not less
    ],
)
def test_what_a_node_can_still_allocate_is_read_in_any_unit(
    allocatable: str, requests: str, free: str
) -> None:
    rows = f"n|{allocatable}|||True\n--\nn|ns|Running|{requests}\n"
    done = _lib(f"printf %b {rows!r} | k8s::_free mine")
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == free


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


@pytest.mark.parametrize("end", ["exit 1", "kill -TERM $PPID; sleep 1", "kill -INT $PPID; exit 1"])
def test_a_run_that_ends_early_leaves_no_key_behind(tmp_path: Path, end: str) -> None:
    """The key files and the database's password were left in /tmp when the step that makes their
    Secrets failed or was interrupted; k3s's join token always was."""
    scratch, seen, bin_ = tmp_path / "scratch", tmp_path / "seen", tmp_path / "bin"
    scratch.mkdir()
    bin_.mkdir()
    kubectl = bin_ / "kubectl"
    kubectl.write_text(
        '#!/bin/sh\ncase "$*" in *"create secret"*) '
        f'wc -c "$TMPDIR"/*/secret.key >{seen}; {end} ;; *"get secret"*) exit 1 ;; esac\n'
    )
    kubectl.chmod(0o755)
    main = INSTALLER.read_text(encoding="utf-8")
    script = tmp_path / "steps.sh"
    script.write_text(
        main[: main.index("\nusage()")].replace("${BASH_SOURCE[0]}", str(INSTALLER))
        + f"\nCFG=([namespace]=noc [db]=bundled [backup]=local [exposure]=internal"
        f" [state]={tmp_path}/state [join]=10.0.0.1 [join_token_file]={kubectl})\n"
        "k3s::ask\nui::log_start\nui::step Secrets\nk8s::_secrets\n"
    )
    env = os.environ | {
        "PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}",
        "TMPDIR": str(scratch),
        "NETCORENOC_LOG_DIR": str(tmp_path / "log"),
    }
    done = subprocess.run(
        ["bash", str(script)], capture_output=True, text=True, env=env, timeout=30
    )
    assert done.returncode != 0
    assert seen.read_text().startswith("45 "), "the step had the key file in hand"
    assert list(scratch.iterdir()) == [], done.stdout + done.stderr


def test_the_key_files_are_keys_the_appliance_takes(tmp_path: Path) -> None:
    """ADR #553: the installer wrote 44 letters and digits (sys::random), no base64 the vault
    takes: the appliance stopped at "key 1 is not a base64 secret key" on every k3s install."""
    done = _lib("for i in 1 2 3 4 5 6 7 8; do sys::key; done")
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert len(lines) == 8 and len(set(lines)) == 8
    for line in lines:  # as src/netcorenoc/crosscutting/sealing/vault.py parses a key file's line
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


def test_the_cluster_dns_runs_on_up_to_three_servers(tmp_path: Path) -> None:
    """ADR #557: k3s's single CoreDNS went down with its server, and every name in the cluster
    with it. One per Ready node, at most three; a count already as high is left alone."""
    cases = (("3", "1", "--replicas=3"), ("5", "1", "--replicas=3"), ("2", "1", "--replicas=2"),
             ("1", "1", None), ("3", "3", None))  # fmt: skip
    for ready, have, said in cases:
        env = _fake(
            tmp_path, "kubectl",
            f'case "$*" in "get nodes"*) i=0; while [ $i -lt {ready} ]; do echo "n$i Ready x"; '
            f'i=$((i+1)); done ;; *jsonpath*) echo {have} ;; *) echo "kubectl $*" ;; esac\n',
        )  # fmt: skip
        done = _lib("k3s::_dns", **env)
        assert done.returncode == 0, done.stderr
        if said:
            assert (
                f"kubectl -n kube-system scale deployment/coredns {said}"
                in done.stdout + done.stderr
            )
        else:
            assert "scale" not in done.stdout + done.stderr, (ready, have)


def test_the_image_reaches_every_server_before_the_release_asks_for_it(tmp_path: Path) -> None:
    """ADR #557: a server whose mirror lost its peers is named, with what to do, before the
    release waits on it; one that pulls is left with a copy, and the pods that pulled are gone."""
    script = (
        'case "$*" in "get nodes"*) printf "noc-1 Ready x\\nnoc-2 Ready x\\nnoc-3 Ready x\\n" ;; '
        '*netcorenoc-image-noc-2*jsonpath*) echo "Pending/ImagePullBackOff" ;; '
        '*jsonpath*) echo "Succeeded/" ;; *) cat >/dev/null; echo "kubectl $*" ;; esac\n'
    )
    env = _fake(tmp_path, "kubectl", script)
    done = _lib(
        'ui::busy() { "$@"; }; sleep() { :; }; CFG[image]=netcorenoc.invalid/netcorenoc:1; '
        "k3s::_spread",
        **env,
    )
    said = done.stdout + done.stderr
    assert done.returncode != 0
    assert "mirror on noc-2 has not served the image in a minute: waiting" in said, said
    assert said.count("apply -f") > 3, "a stuck pod is made again while the mirror restarts"
    assert "noc-2 cannot get the image" in said and "sudo systemctl restart k3s` on noc-2" in said
    assert "noc-3 cannot" not in said
    assert (
        "delete pod netcorenoc-image-noc-3" in said and "delete pod netcorenoc-image-noc-2" in said
    )
    pod = _lib("CFG[image]=netcorenoc.invalid/netcorenoc:1; k3s::_pull_pod noc-3").stdout
    for line in ("nodeName: noc-3", "automountServiceAccountToken: false", 'command: ["true"]',
                 "runAsNonRoot: true", "drop: [ALL]"):  # fmt: skip
        assert line in pod, pod


def test_a_server_whose_mirror_restarts_itself_gets_the_image(tmp_path: Path) -> None:
    """ADR #557: the mirror that lost its peers comes back when its k3s restarts (the timer does
    it); the pod made again after that pulls, and the release goes on with no error."""
    healed = tmp_path / "healed"
    script = (
        'case "$*" in "get nodes"*) printf "noc-1 Ready x\\nnoc-2 Ready x\\n" ;; '
        f'*"delete pod netcorenoc-image-noc-2"*--wait=true*) touch {healed} ;; '
        f'*netcorenoc-image-noc-2*jsonpath*) [ -f {healed} ] && echo "Succeeded/" '
        '|| echo "Pending/ErrImagePull" ;; '
        '*jsonpath*) echo "Succeeded/" ;; '
        '*) cat >/dev/null; echo "kubectl $*" ;; esac\n'
    )
    env = _fake(tmp_path, "kubectl", script)
    done = _lib("sleep() { :; }; CFG[image]=netcorenoc.invalid/netcorenoc:1; k3s::_spread", **env)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "has not served the image" in done.stderr and healed.exists()


def test_every_server_restarts_its_own_k3s_when_the_mirror_is_down(tmp_path: Path) -> None:
    """ADR #557: k3s's mirror stays closed after a start without its bootstrap peer (the lab's
    power loss); a timer on each server restarts k3s when TCP 5001 is closed, and only then."""
    plan = _lib("sys::systemd() { true; }; DRY_RUN=1; k3s::_mirror_watch").stdout
    for line in ("write /usr/local/sbin/netcorenoc-mirror-check (mode 0755)",
                 "OnUnitActiveSec=5min", "RandomizedDelaySec=2min", "Type=oneshot",
                 "systemctl enable --now netcorenoc-mirror-check.timer"):  # fmt: skip
        assert line in plan, plan
    check = tmp_path / "check"
    check.write_text(_lib("k3s::_mirror_check").stdout)
    linted = subprocess.run(["shellcheck", "-s", "sh", str(check)], capture_output=True, text=True)
    assert linted.returncode == 0, linted.stdout
    calls = tmp_path / "calls"
    systemctl = (
        f'echo "systemctl $*" >> {calls}; '
        'case "$*" in show*) echo -500000000 ;; esac\n'  # k3s up long enough, on any host
    )
    for port, restarts in (("LISTEN 0 4096 10.77.0.12:5001 0.0.0.0:*", False), ("", True)):
        calls.unlink(missing_ok=True)
        env = {
            **_fake(tmp_path, "systemctl", systemctl),
            **_fake(tmp_path, "ss", f"echo '{port}'\n"),
        }
        env["NETCORENOC_MIRROR_STAMP"] = str(tmp_path / f"stamp-{restarts}")
        done = subprocess.run(
            ["sh", str(check)], capture_output=True, text=True, env={**os.environ, **env}
        )
        assert done.returncode == 0, done.stderr
        assert ("systemctl restart k3s" in calls.read_text()) is restarts, (port, calls.read_text())
    again = subprocess.run(
        ["sh", str(check)], capture_output=True, text=True, env={**os.environ, **env}
    )
    assert "less than an hour ago" in again.stderr, "one restart an hour, at most"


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


# ADR #554: two ways to show the work, the probable cause of a failure, and what comes after Done.


@pytest.mark.parametrize(
    ("printed", "cause"),
    [
        # ADR #557: a server that joins a k3s cluster (read from k3s's journal by `doctor`).
        ("Node password rejected, duplicate hostname or contents of '/etc/rancher/node/password'",
         "already has this host's name"),
        ("failed to validate token: token CA hash does not match the Cluster CA certificate hash",
         "does not match this cluster's"),
        ("etcd cluster join failed: dial tcp 10.77.0.11:2380: connect: connection refused",
         "could not join etcd"),
        ("write /var/lib/docker/tmp: no space left on device", "The disk is full."),
        ("curl: (6) Could not resolve host: github.com", "cannot resolve names (DNS)"),
        ("Err:1 http://deb.debian.org/debian trixie InRelease", "deb.debian.org"),
        ("toomanyrequests: You have reached your pull rate limit", "rate limit"),
        ("Error starting userland proxy: listen udp4 0.0.0.0:162: bind: address already in use",
         "already taken"),
        ("0/1 nodes are available: 1 Insufficient cpu.", "less CPU or memory"),
        ("SSL certificate problem: unable to get local issuer certificate", "inspects TLS"),
        ('{"ts": 1.0, "level": "ERROR", "logger": "x", "message": "database refused the role"}',
         "the appliance stopped with: database refused the role"),
        ("netcorenoc  | 2026-12-20 12:00:00,123 ERROR spool directory is not writable",
         "the appliance stopped with: spool directory is not writable"),
        ("Back-off restarting failed container netcorenoc", "starts and stops again"),
        ("HEAD https://registry-1.docker.io/v2/library/postgres/manifests/18: 429 Too Many "
         "Requests", "rate limit"),
        ("fetching https://dl-cdn.alpinelinux.org/alpine/v3.24/main/APKINDEX.tar.gz: HTTP 403",
         "Alpine's package mirror"),
        ("Traceback (most recent call last):\n  ctx.load_cert_chain(certfile)\n"
         "ssl.SSLError: [SSL] PEM lib (_ssl.c:4236)", "certificate or its key cannot be used"),
        ("Traceback (most recent call last):\n  File \"x.py\", line 1\n"
         "ValueError: the spool is not a directory", "stopped with: ValueError: the spool"),
        # ADR #555, the two-node lab: Debian's containerd and a cluster's pod network.
        ('eg-gateway-helm-certgen-mx6md  FailedCreatePodSandBox  plugin type="calico" '
         'failed (add): failed to find plugin "calico" in path [/usr/lib/cni]',
         'bin_dir = "/opt/cni/bin"'),
        ('Internal error occurred: failed calling webhook "webhook.cert-manager.io": failed to '
         'call webhook: Post "https://cert-manager-webhook.cert-manager.svc:443/validate": '
         "dial tcp 10.104.241.253:443: connect: connection refused",
         "pod network between the nodes"),
    ],
)  # fmt: skip
def test_a_failure_is_read_for_its_probable_cause(printed: str, cause: str) -> None:
    done = _lib(f"printf '%b\\n' {printed!r} | diag::cause")  # %b: each \\n is a line
    assert done.returncode == 0, done.stderr
    assert "Probable cause:" in done.stdout and "What to do:" in done.stdout
    assert cause in done.stdout, done.stdout


def test_a_failure_nothing_explains_has_no_cause() -> None:
    done = _lib("printf 'something nobody has seen\\n' | diag::cause")
    assert done.returncode == 1 and done.stdout == ""


def _steps(tmp_path: Path, body: str, **env: str) -> tuple[subprocess.CompletedProcess[str], str]:
    """``body`` after the log started, as the installer does after "Go ahead?"; the log's text."""
    logs = tmp_path / "logs"
    done = _lib(
        "declare -a ORIGINAL_ARGS=(--mode compose); CFG[mode]=compose; ui::log_start; " + body,
        NETCORENOC_LOG_DIR=str(logs), **env,
    )  # fmt: skip
    (log,) = logs.glob("install-*.log")
    assert log.stat().st_mode & 0o777 == 0o600 and logs.stat().st_mode & 0o777 == 0o700
    return done, log.read_text()


def test_the_standard_mode_shows_one_line_a_step_and_logs_the_rest(tmp_path: Path) -> None:
    done, log = _steps(
        tmp_path, "ui::step Building; sys::run sh -c 'echo built-it'; ui::section Done"
    )
    assert done.returncode == 0, done.stderr
    assert "✔ Building" in done.stdout and "==> Done" in done.stdout
    assert "built-it" not in done.stdout, "a command's own output goes to the log only"
    assert "+ sh -c" in log and "built-it" in log and "done Building" in log
    assert f"The whole log: {tmp_path / 'logs'}" in done.stdout


def test_the_debug_mode_shows_every_command_and_its_output(tmp_path: Path) -> None:
    done, log = _steps(
        tmp_path, "ui::step Building; sys::run sh -c 'echo built-it'", UI_MODE="debug"
    )
    assert done.returncode == 0, done.stderr
    assert "+ sh -c" in done.stdout and "built-it" in done.stdout
    assert re.search(r"==> Building \d\d:\d\d:\d\d", done.stdout), "the clock, per step"
    assert "built-it" in log


def test_a_failure_says_where_the_probable_cause_and_the_log(tmp_path: Path) -> None:
    done, log = _steps(
        tmp_path,
        "ui::step Pulling; sys::run sh -c 'echo \"toomanyrequests: rate\" >&2; exit 1' "
        "|| ui::die 'the images could not be pulled'",
    )
    assert done.returncode == 1
    assert "✘ Pulling" in done.stdout
    assert "Probable cause: Docker Hub's rate limit" in done.stderr
    assert "toomanyrequests" in done.stderr, "the step's last lines, the terminal never saw them"
    assert "The whole log:" in done.stderr and "FAILED Pulling" in log


def test_a_failure_with_no_known_cause_suggests_the_debug_mode(tmp_path: Path) -> None:
    done, _ = _steps(
        tmp_path, "ui::step Odd; sys::run sh -c 'echo unheard-of; exit 1' || ui::die 'it failed'"
    )
    assert done.returncode == 1
    assert "No known cause matched" in done.stderr and "--debug" in done.stderr


def test_a_container_that_fails_has_its_log_shown_with_the_password_hidden(
    tmp_path: Path,
) -> None:
    """What failed says why in its own log; the first administrator's password, printed there
    once, is never copied to the terminal or the install log."""
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "docker").write_text(
        "#!/bin/sh\n"
        'case "$*" in\n'
        '  *--format*) echo "netcorenoc exited 1 "; echo "netcorenoc-db-1 running 0 healthy" ;;\n'
        '  logs*) printf "bootstrap admin\\n  username: admin\\n  password: %s\\n'
        'boom: the spool is not writable\\n" "$SECRET" ;;\n'
        '  *) echo "NAME STATE" ;;\n'
        "esac\n"
    )
    (fake / "docker").chmod(0o755)
    done, log = _steps(
        tmp_path, "ui::step Starting; compose::_failed docker compose",
        PATH=f"{fake}{os.pathsep}{os.environ['PATH']}", SECRET=SECRET,
    )  # fmt: skip
    assert done.returncode == 1
    out = done.stdout + done.stderr
    assert "netcorenoc, last lines of its log" in out and "the spool is not writable" in out
    assert "netcorenoc-db-1, last lines" not in out, "a healthy container's log is not shown"
    assert SECRET not in out and SECRET not in log
    assert "hidden" in log


def test_the_debug_mode_goes_along_through_sudo(tmp_path: Path) -> None:
    """NETCORENOC_DEBUG=1 does not cross sudo (it drops the environment): --debug does."""
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "id").write_text('#!/bin/sh\n[ "$1" = -u ] && echo 1000 || exec /usr/bin/id "$@"\n')
    (fake / "sudo").write_text('#!/bin/sh\necho "SUDO $*"\n')
    for tool in fake.iterdir():
        tool.chmod(0o755)
    done = subprocess.run(
        ["bash", str(INSTALLER), "--yes", "--mode", "compose"], capture_output=True, text=True,
        env={**os.environ, "PATH": f"{fake}:{os.environ['PATH']}", "NETCORENOC_DEBUG": "1"},
        stdin=subprocess.DEVNULL, timeout=60,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    assert f"SUDO bash {INSTALLER} --mode compose --debug" in done.stdout, done.stdout


def test_after_done_the_installer_records_itself_and_teaches_the_first_steps(
    tmp_path: Path,
) -> None:
    out = _dry(tmp_path, "--mode", "compose", "--hostname", "noc.lan")
    assert "install.conf (mode 0644)" in out and "| MODE=compose" in out
    assert "| URL=https://noc.lan:8080/" in out and "| TLS=lan" in out
    assert "/netcorenoc (mode 0755)" in out and "deploy/install/netcorenoc-ctl" in out
    done = out.split("==> Done")[-1]
    for line in (
        "netcorenoc password",
        "netcorenoc ca > netcorenoc-ca.crt",
        "UDP 162",
        "netcorenoc keys",
        "netcorenoc status",
        "docs/first-steps.md",
        "SNMPv3",
    ):
        assert line in done, (line, done)  # fmt: skip
    assert "grep" not in done, "no log to search by hand: `netcorenoc password` does it"


def test_after_done_on_k3s_traps_take_the_proxy_from_the_appliance(tmp_path: Path) -> None:
    out = _dry(tmp_path, "--mode", "k3s", "--hostname", "noc.lan")
    done = out.split("==> Done")[-1]
    assert "| TLS=internal" in out and "| NAMESPACE=netcorenoc" in out
    assert "Add a broker → Remote proxy" in done, "the page gives the command (ADR #562)"
    assert "netcorenoc ca --install" in done and "values.yaml" in done


def _ctl(tmp_path: Path, conf: str, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
    path = tmp_path / "install.conf"
    path.write_text(conf)
    return subprocess.run(
        ["bash", str(CTL), *args], capture_output=True, text=True, timeout=30,
        env={**os.environ, "NETCORENOC_CONF": str(path), **env},
    )  # fmt: skip


def test_the_everyday_command_helps_without_an_installation(tmp_path: Path) -> None:
    done = subprocess.run(
        ["bash", str(CTL), "help"], capture_output=True, text=True, timeout=30,
        env={**os.environ, "NETCORENOC_CONF": str(tmp_path / "none")},
    )  # fmt: skip
    assert done.returncode == 0
    for command in ("status", "logs", "password", "ca", "keys", "doctor"):
        assert f"netcorenoc {command}" in done.stdout
    missing = _ctl(tmp_path, "", "status")
    assert missing.returncode == 1 and "names no mode" in missing.stderr


def test_the_everyday_command_reads_its_record_as_data(tmp_path: Path) -> None:
    """install.conf is never sourced: a line that would run a command is only an unknown key."""
    canary = tmp_path / "ran"
    done = _ctl(
        tmp_path, f"MODE=compose\nURL=https://noc.lan:8080/\n$(touch {canary})=1\nSOURCE=/x\n",
        "url",
    )  # fmt: skip
    assert done.returncode == 0 and done.stdout == "https://noc.lan:8080/\n"
    assert not canary.exists()


def test_the_everyday_command_shows_what_it_runs_and_hides_the_password(tmp_path: Path) -> None:
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "docker").write_text(
        "#!/bin/sh\n"
        'printf "netcorenoc  | bootstrap admin\\nnetcorenoc  |   username: admin\\n'
        'netcorenoc  |   password: %s\\nnetcorenoc  | started\\n" "$SECRET"\n'
    )
    (fake / "docker").chmod(0o755)
    conf = "MODE=compose\nSOURCE=/opt/netcorenoc\nURL=https://noc.lan:8080/\nTLS=lan\n"
    env = {"PATH": f"{fake}{os.pathsep}{os.environ['PATH']}", "SECRET": SECRET}
    logs = _ctl(tmp_path, conf, "logs", **env)
    assert logs.returncode == 0, logs.stderr
    assert "→ docker compose --project-directory /opt/netcorenoc" in logs.stderr
    assert SECRET not in logs.stdout and "(hidden: netcorenoc password)" in logs.stdout
    password = _ctl(tmp_path, conf, "password", **env)
    assert password.returncode == 0, password.stderr
    assert SECRET in password.stdout and "username: admin" in password.stdout


def _fake(tmp_path: Path, name: str, script: str) -> dict[str, str]:
    fake = tmp_path / "bin"
    fake.mkdir(exist_ok=True)
    (fake / name).write_text("#!/bin/sh\n" + script)
    (fake / name).chmod(0o755)
    return {"PATH": f"{fake}{os.pathsep}{os.environ['PATH']}"}


def test_the_console_s_fixes_are_everyday_commands(tmp_path: Path) -> None:
    """ADR #556: Settings → Availability copies `netcorenoc restore-drill`, `netcorenoc restart
    backup` and `netcorenoc reconfigure --backup s3`; each runs, and says what it runs."""
    conf = "MODE=compose\nSOURCE=/opt/netcorenoc\nURL=https://noc.lan:8080/\nTLS=lan\nDB=bundled\n"
    env = _fake(tmp_path, "docker", 'echo "docker $*"\n')
    drill = _ctl(tmp_path, conf, "restore-drill", **env)
    assert drill.returncode == 0, drill.stderr
    assert (
        "→ docker exec netcorenoc-backup sh /usr/local/bin/netcorenoc-backup drill" in drill.stderr
    )
    started = _ctl(tmp_path, conf, "restart", "backup", **env)
    assert started.returncode == 0 and "up -d --no-deps backup" in started.stderr
    managed = _ctl(tmp_path, conf.replace("DB=bundled", "DB=managed"), "restart", "backup", **env)
    assert managed.returncode == 1 and "backed up by its provider" in managed.stderr
    assert _ctl(tmp_path, conf, "restart", "everything", **env).returncode == 1
    # The installer again: the answers recorded, then the flag given, which wins; --help so that
    # nothing is installed here.
    again = _ctl(tmp_path, conf + "BACKUP=local\nEXPOSURE=lan\nHOSTNAME=noc.lan\n", "reconfigure",
                 "--backup", "s3", "--help")  # fmt: skip
    assert again.returncode == 0, again.stderr
    assert re.search(
        r"netcorenoc-install --mode compose --dir /opt/netcorenoc --db bundled --backup local "
        r"--exposure lan "
        r"--hostname noc.lan --backup s3 --help",
        again.stderr,
    ), again.stderr
    assert "Modes:" in again.stdout


def test_a_restart_by_reconfigure_keeps_the_first_sign_in_to_say_again(tmp_path: Path) -> None:
    """ADR #557: `nodes add` spreads the release with `reconfigure`, which restarts the appliance
    and so takes the first administrator's one-time password out of its log; it is said again."""
    seen = tmp_path / "seen"
    env = _fake(
        tmp_path, "docker",
        f'[ -e {seen} ] && exit 0; touch {seen}\n'
        'printf "netcorenoc  | bootstrap admin\\nnetcorenoc  |   username: admin\\n'
        'netcorenoc  |   password: %s\\n" "$SECRET"\n',
    )  # fmt: skip
    conf = "MODE=compose\nSOURCE=/opt/netcorenoc\nURL=https://noc.lan:8080/\nTLS=lan\n"
    again = _ctl(tmp_path, conf, "reconfigure", "--help", SECRET=SECRET, **env)
    assert again.returncode == 0, again.stderr
    said = again.stdout.split("Until someone signs in")[-1]
    assert SECRET in said and "username: admin" in said, again.stdout


def test_a_cluster_with_no_backup_off_it_has_nothing_to_rehearse(tmp_path: Path) -> None:
    conf = "MODE=k3s\nNAMESPACE=noc\nSOURCE=/opt/netcorenoc\nURL=https://noc.lan/\nTLS=internal\n"
    env = _fake(tmp_path, "kubectl", "exit 1\n")
    done = _ctl(tmp_path, conf, "restore-drill", KUBECONFIG="/dev/null", **env)
    assert done.returncode == 1 and "sudo netcorenoc reconfigure --backup s3" in done.stderr


def test_the_record_keeps_the_choices_and_no_secret(tmp_path: Path) -> None:
    out = _lib(
        "CFG=([mode]=compose [source]=/x [hostname]=noc.lan [exposure]=lan [db]=managed "
        "[backup]=provider [db_url]=postgres://u:pw@h/d [console_port]=8443); finish::conf"
    ).stdout
    for line in ("DB=managed", "BACKUP=provider", "EXPOSURE=lan", "HOSTNAME=noc.lan",
                 "CONSOLE_PORT=8443"):  # fmt: skip
        assert f"\n{line}\n" in out, out
    assert "pw@" not in out and "DB_URL" not in out


def test_the_host_is_sized_for_the_devices_over_two_years() -> None:
    """ADR #554: the steps of docs/install.md#sizing, the smallest that holds the devices."""
    for devices, step in (
        ("1", "S 2 4 40"),
        ("50", "S 2 4 40"),
        ("51", "M 4 8 100"),
        ("2000", "L 8 16 200"),
        ("10000", "XL 16 32 800"),
        ("10001", "XXL 0 0 0"),
    ):
        done = _lib(f"sizing::tier {devices}")
        assert done.stdout.strip() == step, (devices, done.stdout)  # fmt: skip


def test_a_host_below_the_advice_is_warned_and_the_install_goes_on(tmp_path: Path) -> None:
    """The owner's choice: warn and go on; only below what the install needs does it stop."""
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "nproc").write_text("#!/bin/sh\necho 1\n")
    (fake / "nproc").chmod(0o755)
    done = _lib(
        "CFG[mode]=compose; CFG[devices]=4000; DRY_RUN=1; sizing::report; echo tier=${CFG[tier]}",
        PATH=f"{fake}{os.pathsep}{os.environ['PATH']}",
    )
    assert done.returncode == 0, done.stderr
    assert "Sizing for 4000 devices over two years" in done.stdout
    assert re.search(r"CPUs\s+16\s+1\s+\S*below", done.stdout), done.stdout
    assert "short of: 16 CPUs" in done.stderr and "It installs and runs" in done.stderr
    assert "tier=XL" in done.stdout
    many = _lib("CFG[mode]=k3s; CFG[devices]=20000; sizing::report")
    assert "three Kubernetes nodes and a managed database" in many.stderr


def test_the_devices_size_the_containers_and_the_database_volumes(tmp_path: Path) -> None:
    compose = _dry(tmp_path, "--mode", "compose", "--devices", "1500", "--hostname", "noc.lan")
    assert re.search(r'limits: \{cpus: "\d\.0", memory: 2G\}   # 1500 devices', compose)
    assert "  postgres:\n    |     deploy:" in compose
    small = _dry(tmp_path, "--mode", "compose", "--devices", "30", "--hostname", "noc.lan")
    assert "deploy:" not in small.split("docker-compose.override.yml")[1].split("+ ")[0]
    k3s = _dry(tmp_path, "--mode", "k3s", "--devices", "5000", "--hostname", "noc.lan")
    assert "storage: {size: 200Gi}" in k3s and "walStorage: {size: 50Gi}" in k3s
    refused = subprocess.run(
        ["bash", str(INSTALLER), "--dry-run", "--yes", "--mode", "compose", "--devices", "lots"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60,
    )  # fmt: skip
    assert refused.returncode != 0 and "a number of devices" in refused.stderr


def test_the_trap_socket_gets_room_for_a_burst(tmp_path: Path) -> None:
    out = _dry(tmp_path, "--mode", "compose", "--hostname", "noc.lan")
    if int(Path("/proc/sys/net/core/rmem_max").read_text()) < 33554432:
        assert "/etc/sysctl.d/90-netcorenoc.conf" in out
        assert "sysctl -q -w net.core.rmem_max=33554432" in out


def test_settings_given_at_install_reach_compose_and_the_chart(tmp_path: Path) -> None:
    """ADR #554: --env NAME=VALUE, checked before anything is done, written where each
    deployment reads it, and kept for the next run."""
    compose = _dry(
        tmp_path, "--mode", "compose", "--devices", "30", "--hostname", "noc.lan",
        "--env", "ALLOWLIST=10.0.0.0/8,192.168.1.0/24", "--env", "NETCORENOC_REARM_S=1800",
    )  # fmt: skip
    assert "settings   ALLOWLIST=10.0.0.0/8,192.168.1.0/24; REARM_S=1800" in compose
    assert '|       NETCORENOC_ALLOWLIST: "10.0.0.0/8,192.168.1.0/24"' in compose
    assert "settings.env (mode 0644)" in compose and "| NETCORENOC_REARM_S=1800" in compose
    k3s = _dry(
        tmp_path, "--mode", "k3s", "--hostname", "noc.lan", "--env", "RETENTION_DAYS=30",
        "--env", "DB_READERS=8", "--env", "SPOOL_MAX_MB=4096",
    )  # fmt: skip
    assert "|   retentionDays: 30" in k3s
    assert '|   trustedProxies: ["10.42.0.0/16"]' in k3s, "k3s's pod network, by default"
    assert '|     - {name: NETCORENOC_DB_READERS, value: "8"}' in k3s
    assert "| persistence: {spoolMaxMB: 4096}" in k3s


@pytest.mark.parametrize(
    ("setting", "why"),
    [
        ("SMTP_PASSWORD=x", "holds a secret"),
        ("SECRET_KEY_FILE=/tmp/k", "holds a secret"),
        ("HTTP_PORT=9000", "the installer's to set"),
        ("DATABASE_URL=postgresql://x", "the installer's to set"),
        ("ALLOWLIST=10.0.0.300/8", "not an address or a CIDR"),
        ("ALLOWLIST=10.0.0.0/8;rm -rf /", "not an address or a CIDR"),
        ("DB_READERS=100", "from 1 to 64"),
        ("RETENTION_DAYS=-1", "above 0"),
        ("LOG_JSON=yes", "1 (on) or 0 (off)"),
        ("FOO=1", "not a setting taken here"),
        ("KPI_TARGET_S=500", "later than KPI_LIMIT_S=120"),
        ("ALLOWLIST", "NAME=VALUE"),
    ],
)
def test_a_setting_the_installer_does_not_take_stops_it_first(setting: str, why: str) -> None:
    done = subprocess.run(
        ["bash", str(INSTALLER), "--dry-run", "--yes", "--mode", "compose", "--env", setting],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60,
    )  # fmt: skip
    assert done.returncode != 0 and why in done.stderr, done.stderr
    assert "The plan" not in done.stdout


def test_settings_are_kept_for_the_next_run_and_one_can_be_removed(tmp_path: Path) -> None:
    state = tmp_path / "state"
    state.mkdir()
    (state / "settings.env").write_text(
        "# kept\nNETCORENOC_ALLOWLIST=10.0.0.0/8\nNETCORENOC_REARM_S=600\nNETCORENOC_FOO=1\n"
    )
    done = _lib(
        f"CFG[state]={state}; SETTINGS_ARGS=(REARM_S= RETENTION_DAYS=14); settings::load; "
        "settings::env"
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout == "NETCORENOC_ALLOWLIST=10.0.0.0/8\nNETCORENOC_RETENTION_DAYS=14\n"
    assert "NETCORENOC_FOO" not in done.stdout and "left out" in done.stderr


def test_a_failure_is_reported_once(tmp_path: Path) -> None:
    """The EXIT trap's status re-entered the ERR trap: every failure was said twice, the second
    time as "stopped at ui.sh:1 (exit 1): exit 1"."""
    lib = INSTALLER.parent / "lib"
    script = tmp_path / "steps.sh"
    script.write_text(
        "set -Eeuo pipefail\n"
        + "".join(f". {p}\n" for p in sorted(lib.glob("*.sh")))
        + "declare -A CFG=([mode]=compose); ORIGINAL_ARGS=()\n"
        "trap 'sys::stopped $? \"$BASH_COMMAND\"' ERR\n"
        "ui::log_start\nui::step Pulling\nsys::run sh -c 'exit 3' || ui::die 'it failed'\n"
    )
    done = subprocess.run(
        ["bash", str(script)], capture_output=True, text=True, timeout=30,
        env={**os.environ, "NETCORENOC_LOG_DIR": str(tmp_path / "logs")},
    )  # fmt: skip
    assert done.returncode == 1
    assert done.stderr.count("error: it failed") == 1, done.stderr
    assert "stopped at" not in done.stderr


def test_a_build_that_failed_is_not_called_a_container_that_did_not_come_up(
    tmp_path: Path,
) -> None:
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "docker").write_text("#!/bin/sh\nexit 0\n")  # `ps -a -q`: no container made
    (fake / "docker").chmod(0o755)
    done, _ = _steps(
        tmp_path, "ui::step Building; compose::_failed docker compose",
        PATH=f"{fake}{os.pathsep}{os.environ['PATH']}",
    )  # fmt: skip
    assert done.returncode == 1
    assert "could not build or pull the images" in done.stderr
    assert "The containers:" not in done.stdout + done.stderr


def test_each_debian_family_release_is_told_its_own_compose_package(tmp_path: Path) -> None:
    """Debian 13 was told `docker-compose-v2`, Ubuntu's name for it (a lab host found it)."""
    release = tmp_path / "os-release"
    for lines, fix in (
        ("ID=ubuntu\nVERSION_ID=24.04", "docker.io docker-compose-v2"),
        ('ID=linuxmint\nID_LIKE="ubuntu debian"\nVERSION_ID=22', "docker.io docker-compose-v2"),
        ("ID=debian\nVERSION_ID=13", "sudo apt install docker.io docker-compose docker-buildx"),
        ("ID=debian\nVERSION_ID=12", "docker-ce and docker-compose-plugin"),
    ):
        release.write_text(lines + "\n")
        done = _lib("host::detect; host::fix docker", HOST_OS_RELEASE=str(release))
        assert fix in done.stdout, (lines, done.stdout, done.stderr)


def test_a_certificate_that_cannot_be_used_is_found(tmp_path: Path) -> None:
    """A corrupt certificate was kept, and the appliance stopped at its next start ("[SSL] PEM
    lib") after an install that said Done: a certificate is checked against its key."""
    if not shutil.which("openssl"):
        pytest.fail("openssl is needed")
    crt, key, other = tmp_path / "tls.crt", tmp_path / "tls.key", tmp_path / "other.key"
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
         "-nodes", "-days", "90", "-subj", "/CN=noc.lan", "-keyout", str(key), "-out", str(crt)],
        check=True, capture_output=True,
    )  # fmt: skip
    subprocess.run(
        ["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256",
         "-out", str(other)], check=True, capture_output=True,
    )  # fmt: skip
    assert _lib(f"compose::_pair {crt} {key}").returncode == 0
    assert _lib(f"compose::_pair {crt} {other}").returncode == 1, "not its key"
    (tmp_path / "bad.crt").write_text("not a certificate\n")
    assert _lib(f"compose::_pair {tmp_path / 'bad.crt'} {key}").returncode == 1


def test_a_long_step_title_keeps_the_times_in_line() -> None:
    done = _lib("ui::_fit " + "x" * 70 + "; echo; ui::_fit short")
    first, second = done.stdout.splitlines()
    assert first == "x" * 55 + "..." and second == "short"

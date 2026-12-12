"""Deployment-hardening assertions for the v0.5.0 security review (F15, F16, F18).

Text-based and stdlib-only (no YAML dependency): the committed deployment artifacts must express
the hardened run, the sdist/image must not carry tests or secrets, and no secret may sit in a
compose/image layer. These back the SECURITY-REVIEW-0.5 findings with passing regression tests.
"""

from __future__ import annotations

from pathlib import Path

import dockerignore
import paths

REPO_ROOT = paths.REPO_ROOT


def _read(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


# --- F15: docker-compose hardening + no secret in the compose file --------------------------


def test_compose_reproduces_the_hardened_run() -> None:
    compose = _read("docker-compose.yml")
    for directive in (
        "read_only: true",
        "cap_drop:",
        "- ALL",
        "no-new-privileges:true",
        "tmpfs:",
        "/tmp",
        "netcorenoc-data:/home/netcorenoc",  # named volume for the DB
        "restart: unless-stopped",
        "healthcheck:",
        "/healthz",
        "${NETCORENOC_TRAP_PORT:-162}:${NETCORENOC_TRAP_PORT:-162}/udp",
        "8080:8080",
    ):
        assert directive in compose, (
            f"docker-compose.yml missing hardening directive: {directive!r}"
        )


def test_the_trap_port_setting_reaches_the_process() -> None:
    """v0.28.0. `.env.example` told an operator to set `NETCORENOC_TRAP_PORT=1162`, and the compose
    file neither passed it to the container nor mapped it: the process kept listening on 162 while
    the host published nothing there. Measured on a fresh deployment following the README."""
    active = [
        line.split("  #")[0].strip()  # without the trailing comment
        for line in _read("docker-compose.yml").splitlines()
        if not line.lstrip().startswith("#")
    ]
    assert "NETCORENOC_TRAP_PORT: ${NETCORENOC_TRAP_PORT:-162}" in active
    assert '- "${NETCORENOC_TRAP_PORT:-162}:${NETCORENOC_TRAP_PORT:-162}/udp"' in active


def test_compose_binds_trap_port_with_single_added_capability() -> None:
    # Look only at active (non-comment) lines so explanatory comments don't confuse the check.
    active = "\n".join(
        line
        for line in _read("docker-compose.yml").splitlines()
        if not line.lstrip().startswith("#")
    )
    assert "cap_drop:" in active and "- ALL" in active
    assert (
        "cap_add:" in active and "- CAP_NET_BIND_SERVICE" in active
    )  # the one deliberate add-back
    # drop-all-then-add-one posture: the drop precedes the add.
    assert active.index("cap_drop:") < active.index("cap_add:")


def test_no_secret_material_in_compose_or_env_example() -> None:
    for rel in ("docker-compose.yml", ".env.example"):
        text = _read(rel)
        assert "BEGIN " not in text and "PRIVATE KEY" not in text, f"key material in {rel}"
        # env values are references/blank/commented — never an inline password/token literal.
        for bad in ("PASSWORD=", "SECRET="):
            for line in text.splitlines():
                if line.lstrip().startswith("#"):
                    continue
                assert bad not in line, f"inline secret in {rel}: {line!r}"


def _uncomment(compose: str, tag: str) -> list[str]:
    """What an operator gets by deleting the ``# `` in front of every line ending in ``# [tag]``."""
    out = []
    for line in compose.splitlines():
        stripped = line.lstrip()
        if line.rstrip().endswith(f"# [{tag}]") and stripped.startswith("# "):
            line = line[: len(line) - len(stripped)] + stripped[2:]
        out.append(line)
    return out


def test_every_situation_in_the_header_has_lines_to_uncomment() -> None:
    """One compose file, its options commented in place (S7). A tag the header promises and the
    body lacks would send an operator looking for lines that are not there."""
    compose = _read("docker-compose.yml")
    for tag in ("managed-db", "tls", "brokers"):
        assert f"#   [{tag}]" in compose, f"the header does not explain [{tag}]"
        changed = [
            new
            for old, new in zip(compose.splitlines(), _uncomment(compose, tag), strict=True)
            if old != new
        ]
        assert changed, f"no line ends in # [{tag}], so there is nothing to uncomment"
        for line in changed:
            indent = len(line) - len(line.lstrip())
            assert indent % 2 == 0, f"[{tag}] uncomments to a misindented line: {line!r}"
    assert "# [high-port]" in compose, "the capability line to remove is not tagged"


def test_uncommenting_managed_db_mounts_the_password_and_nothing_else() -> None:
    """Compose's own parser runs on it in CI; this pins the shape offline: the appliance mounts
    `db_password`, the file is declared at the top level, and no other line changes."""
    compose = _read("docker-compose.yml")
    lines = _uncomment(compose, "managed-db")
    active = [line.split("#")[0].rstrip() for line in lines if not line.lstrip().startswith("#")]
    assert "    secrets:" in active and "      - db_password" in active
    top = active.index("secrets:")
    assert active[top + 1 : top + 3] == ["  db_password:", "    file: ./secrets/db_password.txt"]
    service = max(i for i, line in enumerate(active[:top]) if line == "  netcorenoc:")
    assert service < active.index("    secrets:") < top, "the mount is not in the appliance"
    changed = sum(1 for a, b in zip(compose.splitlines(), lines, strict=True) if a != b)
    assert changed == 5


def test_env_is_git_ignored_and_only_example_is_committed() -> None:
    gitignore = _read(".gitignore")
    assert any(line.strip() == ".env" for line in gitignore.splitlines()), ".env must be ignored"
    assert (REPO_ROOT / ".env.example").is_file(), ".env.example must be committed"
    assert not (REPO_ROOT / ".env").exists(), "a real .env must never be committed"


# --- F16: systemd unit hardening ------------------------------------------------------------


def test_systemd_unit_is_hardened() -> None:
    unit = _read("deploy/netcorenoc.service")
    for directive in (
        "NoNewPrivileges=true",
        "ProtectSystem=strict",
        "ProtectHome=true",
        "PrivateTmp=true",
        "ReadWritePaths=",
        "RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX",
        "MemoryDenyWriteExecute=true",
        "SystemCallFilter=@system-service",
        "RestrictNamespaces=true",
        "LockPersonality=true",
        "CapabilityBoundingSet=CAP_NET_BIND_SERVICE",
        "AmbientCapabilities=CAP_NET_BIND_SERVICE",
    ):
        assert directive in unit, f"systemd unit missing hardening directive: {directive!r}"


# --- F18: packaging integrity (sdist/image carry no tests or secrets) -----------------------


def test_manifest_prunes_dev_trees_from_sdist() -> None:
    manifest = _read("MANIFEST.in")
    for pruned in ("prune tests", "prune eval", "prune tools", "prune docs"):
        assert pruned in manifest, f"MANIFEST.in must {pruned!r} (keep tests out of the sdist)"
    assert "graft src" in manifest, "MANIFEST.in must ship the whole src/ package"
    assert "global-exclude .env" in manifest and "*.db" in manifest


def test_dockerignore_excludes_secrets_and_dev_trees() -> None:
    di = _read(".dockerignore")
    for excluded in (".git", ".env", "*.db", "tests/", ".venv"):
        assert excluded in di, f".dockerignore must exclude {excluded!r} from the build context"


# --- F130: a COPY source the ignore file removes ------------------------------------------------


def _dockerfiles() -> list[Path]:
    """Every Dockerfile in the tree, **derived by walking it** (Appendix B).

    A list written here is a list that goes stale the day someone adds an image, which is the
    shape of F92/F98/F114/F121. `.git` is skipped because it is not source.
    """
    found = sorted(
        p
        for p in REPO_ROOT.rglob("Dockerfile*")
        if ".git" not in p.parts and p.is_file() and not p.name.endswith(".dockerignore")
    )
    assert found, "no Dockerfile found, so this guard is asserting nothing"
    return found


def test_every_dockerfile_copy_source_survives_the_ignore_file() -> None:
    """**The check v0.17.0 did not have, and the one `docker compose config` cannot be** (F130).

    v0.17.0 shipped an image whose COPY sources the root `.dockerignore` excluded, so `docker
    compose up --build` failed with ``not found``. Its compose file *was* validated before release
    — with `docker compose config`, which parses YAML and never opens `.dockerignore`.

    **This needs no daemon and no registry**, which is the point: the environments this project
    is built in have had neither, so a guard that shells out to `docker build` is a guard that
    skips, and a skipped guard is exactly how the unbuildable image shipped.

    Both halves are derived — the Dockerfiles by walking the tree, the sources by parsing their
    own `COPY`/`ADD` lines — so an image or a source added later is covered without editing this.
    """
    ignore = dockerignore.DockerIgnore.parse(_read(".dockerignore"))
    broken: list[str] = []
    checked = 0
    for dockerfile in _dockerfiles():
        rel = dockerfile.relative_to(REPO_ROOT)
        for source in dockerignore.copy_sources(dockerfile.read_text(encoding="utf-8")):
            checked += 1
            if ignore.excluded(source):
                broken.append(f"{rel} COPY {source} -> {ignore.explain(source)}")
    assert checked, "no COPY source was examined; the Dockerfile parser found nothing"
    assert not broken, (
        "a Dockerfile copies a path the ignore file removes from the build context, so the "
        "image cannot be built:\n  " + "\n  ".join(broken)
    )


def test_the_copy_source_guard_can_actually_fail() -> None:
    """The guard above is green; this is what makes that mean something.

    An assertion over a tree that happens to be correct proves nothing about the assertion. The
    exact pre-fix state — `tests/lab/` excluded with nothing re-including it — is reconstructed
    here and must be reported as broken.
    """
    ignore = dockerignore.DockerIgnore.parse("tests/lab/\ntools/\n")
    assert ignore.excluded("tests/lab/scenarios")
    assert ignore.excluded("tools/trap_replay.py")
    assert "EXCLUDED by 'tests/lab/'" in ignore.explain("tests/lab/ne/agent.py")


def test_the_ignore_matcher_follows_dockers_ordering_and_wildcard_rules() -> None:
    """The matcher's own rules, since the guard is only as good as these.

    Last match wins, a parent's exclusion reaches its children, `*` stays inside one path
    component and `**` crosses them.
    """
    assert not dockerignore.DockerIgnore.parse("a/\n!a/b").excluded("a/b/c.txt")
    assert dockerignore.DockerIgnore.parse("!a/b\na/").excluded("a/b/c.txt"), "order matters"
    assert dockerignore.DockerIgnore.parse("*.db").excluded("x.db")
    assert not dockerignore.DockerIgnore.parse("*.db").excluded("sub/x.db"), "* must not cross /"
    assert dockerignore.DockerIgnore.parse("**/*.db").excluded("sub/x.db")
    assert not dockerignore.DockerIgnore.parse("# a comment\n\n").excluded("anything")


def test_notice_and_third_party_license_present() -> None:
    assert (REPO_ROOT / "NOTICE").is_file(), "Apache-2.0 NOTICE required"
    # v0.22.0: d3 left with the timeline rewrite; the two libraries still bundled are named with
    # their licences beside them, and d3's name does not linger in a notice for code not shipped.
    notice = _read("NOTICE")
    for lib in ("preact", "htm"):
        assert lib in notice
        assert (REPO_ROOT / f"src/netcorenoc/ui/vendor/{lib}.LICENSE").is_file()
    assert "d3" not in notice
    assert not (REPO_ROOT / "src/netcorenoc/ui/vendor/d3.LICENSE").exists()

"""What a release is built from (ADR #569): the files that name its images, the workflow's order and
its permissions, the rulesets, and the installer pulling by digest.

`tools/release_rehearse.sh` does the whole of it against a real registry, in the `Release`
workflow of a pull request; these are the parts that need neither Docker nor Helm.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]  # bandit brings it, already in the lock

import netcorenoc
import release_build
import release_check

import paths

ROOT = paths.REPO_ROOT
WORKFLOWS = ROOT / ".github" / "workflows"
RULESETS = ROOT / ".github" / "rulesets"
IMAGE = f"ghcr.io/leonardosaaads/netcorenoc:9.9.9@sha256:{'a' * 64}"
POSTGRES = f"ghcr.io/leonardosaaads/netcorenoc-postgres:9.9.9@sha256:{'b' * 64}"


def _jobs(workflow: str) -> dict[str, Any]:
    text = (WORKFLOWS / workflow).read_text(encoding="utf-8")
    jobs: dict[str, Any] = yaml.safe_load(text)["jobs"]
    return jobs


# --- the files ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "netcorenoc:9.9.9",
        "ghcr.io/x/netcorenoc:9.9.9",
        f"ghcr.io/x/netcorenoc@sha256:{'a' * 64}",
        f"ghcr.io/x/netcorenoc:9.9.9@sha256:{'a' * 63}",
        f"ghcr.io/x/netcorenoc:9.9.9@sha256:{'a' * 64}\nEVIL=1",
    ],
)
def test_an_image_without_its_digest_is_refused(text: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        release_build.reference(text)


def test_the_packaged_chart_names_the_published_image_by_digest() -> None:
    values = (ROOT / "deploy/helm/netcorenoc/values.yaml").read_text(encoding="utf-8")
    before = yaml.safe_load(values)
    assert before["image"]["repository"] == "ghcr.io/leonardosaaads/netcorenoc"
    assert before["image"]["digest"] == "", "the source names no digest: no image is its own"
    after = yaml.safe_load(release_build.stamped_values(values, IMAGE.replace("ghcr.io", "r:5000")))
    assert after["image"] == before["image"] | {
        "repository": "r:5000/leonardosaaads/netcorenoc",
        "digest": f"sha256:{'a' * 64}",
    }
    assert {k: v for k, v in after.items() if k != "image"} == {
        k: v for k, v in before.items() if k != "image"
    }
    with pytest.raises(ValueError, match="no line"):
        release_build.stamped_values("image: {}\n", IMAGE)


def test_the_source_archive_carries_the_images_and_the_commits_files(tmp_path: Path) -> None:
    env = release_build.images_env(IMAGE, POSTGRES)
    out = tmp_path / "dist"
    out.mkdir()
    archive = release_build.source_archive("9.9.9", env, out)
    with tarfile.open(archive) as tar:
        names = set(tar.getnames())
        member = tar.extractfile("netcorenoc-9.9.9/deploy/images.env")
        assert member is not None and member.read().decode() == env
    assert "netcorenoc-9.9.9/deploy/install/netcorenoc-install" in names
    assert not (ROOT / release_build.IMAGES_ENV).exists(), "it is a release's, never the tree's"
    sums = release_build.checksums(out)
    assert sums == f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n"


def test_the_tag_must_say_the_version_the_files_declare(monkeypatch: pytest.MonkeyPatch) -> None:
    def check(*argv: str) -> int:
        monkeypatch.setattr(sys, "argv", ["release_check.py", *argv])
        return release_check.main()

    assert check() == 0
    assert check("--tag", f"v{netcorenoc.__version__}") == 0
    assert check("--tag", "v0.0.1") == 1
    for malformed in (["--tag"], ["--tag", netcorenoc.__version__], ["--tag", "v1.2"]):
        with pytest.raises(SystemExit, match="not a release's tag"):
            check(*malformed)


def test_the_documents_install_the_version_this_tree_is() -> None:
    """A command to copy names a version: one forgotten would install the release before."""
    pattern = re.compile(
        r"(?:charts/netcorenoc --version |leonardosaaads/(?:charts/)?netcorenoc(?:-postgres)?:"
        r"|noc/netcorenoc:|netcorenoc-(?:postgres-)?)(\d+\.\d+\.\d+)"
    )
    for page in ("README.md", "docs/install.md", "deploy/install/README.md"):
        named = set(pattern.findall((ROOT / page).read_text(encoding="utf-8")))
        assert named == {netcorenoc.__version__}, f"{page} names {named}"


# --- the workflow ---------------------------------------------------------------------------


def test_nothing_is_public_before_a_clean_machine_installed_it() -> None:
    jobs = _jobs("release.yml")

    def before(job: str) -> set[str]:
        needs = jobs[job].get("needs", [])
        direct = {needs} if isinstance(needs, str) else set(needs)
        return direct.union(*(before(name) for name in direct))

    assert before("publish") == {"check", "image", "package", "verify"}
    text = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
    assert text.count("gh release create") == 2, "once in `publish`, once in its comment"
    assert "gh release create" in json.dumps(jobs["publish"])
    # A pull request rehearses, and reaches no job that writes anywhere: every other one waits for
    # `check`, which a pull request does not run.
    assert jobs["rehearse"]["if"] == "github.event_name == 'pull_request'"
    assert jobs["check"]["if"] == "github.event_name == 'push'"
    assert all("check" in before(name) for name in jobs if name not in ("rehearse", "check"))


def test_each_job_may_write_only_what_it_writes() -> None:
    whole = yaml.safe_load((WORKFLOWS / "release.yml").read_text(encoding="utf-8"))
    assert whole["permissions"] == {"contents": "read"}
    writes = {
        name: sorted(k for k, v in job.get("permissions", {}).items() if v == "write")
        for name, job in whole["jobs"].items()
    }
    assert writes == {
        "rehearse": [],
        "check": [],
        "image": ["packages"],
        "package": ["attestations", "id-token", "packages"],
        "verify": [],
        "publish": ["contents"],
    }
    assert whole["jobs"]["verify"]["permissions"] == {}, "it runs the release, as a stranger would"
    text = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
    assert "secrets." not in text, "the run's own token is the only credential"


def test_everything_published_is_signed() -> None:
    steps = _jobs("release.yml")["package"]["steps"]
    signed = [s["with"] for s in steps if "actions/attest@" in s.get("uses", "")]
    assert [s.get("subject-name", s.get("subject-checksums")) for s in signed] == [
        "${{ env.REGISTRY }}/netcorenoc",
        "${{ env.REGISTRY }}/netcorenoc-postgres",
        "${{ env.REGISTRY }}/charts/netcorenoc",
        "dist/SHA256SUMS",
    ]


# --- the rulesets ---------------------------------------------------------------------------


def test_main_requires_every_job_of_ci_by_its_name() -> None:
    ruleset = json.loads((RULESETS / "main.json").read_text(encoding="utf-8"))
    rules = {rule["type"]: rule.get("parameters", {}) for rule in ruleset["rules"]}
    required = [c["context"] for c in rules["required_status_checks"]["required_status_checks"]]
    names = [job["name"] for job in _jobs("ci.yml").values()]
    assert sorted(required) == sorted(names), "import .github/rulesets/main.json again (release.md)"
    assert {"deletion", "non_fast_forward", "pull_request"} <= rules.keys()
    assert ruleset["enforcement"] == "active" and ruleset["bypass_actors"] == []


def test_ci_expects_the_schema_of_the_newest_migration() -> None:
    """CI names the version as a literal, on purpose; a migration added without it must fail here
    and not twenty minutes later there, as 0063 did."""
    text = (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")
    named = re.findall(r'"\$v" = (\d+)|\^version \*(\d+)|at version (\d+):', text)
    folder = ROOT / "src" / "netcorenoc" / "migrations"
    newest = max(int(path.name[:4]) for path in folder.glob("[0-9]*.sql"))
    assert [int(next(filter(None, found))) for found in named] == [newest] * 3


def test_a_release_tag_is_never_moved() -> None:
    ruleset = json.loads((RULESETS / "release-tags.json").read_text(encoding="utf-8"))
    assert ruleset["target"] == "tag"
    assert ruleset["conditions"]["ref_name"]["include"] == ["refs/tags/v*"]
    assert {"deletion", "non_fast_forward", "update"} == {r["type"] for r in ruleset["rules"]}


# --- the installer --------------------------------------------------------------------------


def _release(tmp_path: Path) -> Path:
    """The little of an unpacked release the installer reads in a dry run."""
    folder = tmp_path / "release"
    (folder / "deploy/helm/netcorenoc").mkdir(parents=True)
    shutil.copy(ROOT / "deploy/helm/netcorenoc/Chart.yaml", folder / "deploy/helm/netcorenoc")
    (folder / "deploy/images.env").write_text(release_build.images_env(IMAGE, POSTGRES))
    return folder


def _dry(folder: Path, tmp_path: Path, *args: str) -> str:
    done = subprocess.run(
        [
            "bash", str(ROOT / "deploy/install/netcorenoc-install"), "--dry-run", "--yes",
            "--dir", str(folder), "--state-dir", str(tmp_path / "state"), *args,
        ],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60,
    )  # fmt: skip
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout + done.stderr


def test_compose_pulls_a_releases_images_and_builds_nothing(tmp_path: Path) -> None:
    folder = _release(tmp_path)
    out = _dry(folder, tmp_path, "--mode", "compose", "--hostname", "noc.lan")
    assert f"NETCORENOC_IMAGE={IMAGE}" in out and f"NETCORENOC_POSTGRES_IMAGE={POSTGRES}" in out
    assert "up -d --no-build --wait" in out and "--build" not in out.replace("--no-build", "")
    # What the release before it left, and only ours.
    assert "docker image prune -a -f --filter label=org.opencontainers.image.source=" in out
    built = _dry(folder, tmp_path, "--mode", "compose", "--hostname", "noc.lan", "--build")
    assert "up -d --build --wait" in built and "NETCORENOC_IMAGE" not in built


@pytest.mark.parametrize("mode", ["kubernetes", "k3s"])
def test_a_cluster_runs_a_releases_image_by_digest(tmp_path: Path, mode: str) -> None:
    folder = _release(tmp_path)
    args = ("--mode", mode, "--hostname", "noc.lan", "--backup", "local")
    out = _dry(folder, tmp_path, *args)
    assert 'repository: "ghcr.io/leonardosaaads/netcorenoc"' in out
    assert f'digest: "sha256:{"a" * 64}"' in out
    assert "docker build" not in out and "images import" not in out
    # Your own registry, a port in its name, no digest.
    own = _dry(folder, tmp_path, *args, "--image", "registry.lan:5000/noc/netcorenoc")
    assert 'repository: "registry.lan:5000/noc/netcorenoc"\n' in own.replace("    | ", "")
    assert 'digest: ""' in own


def test_the_images_the_compose_file_runs_can_be_the_published_ones() -> None:
    services = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))["services"]
    image = {name: s["image"] for name, s in services.items()}
    assert image["netcorenoc"] == image["db-migrate"] == "${NETCORENOC_IMAGE:-netcorenoc:local}"
    postgres = {image[name] for name in ("db-secret", "postgres", "backup")}
    assert postgres == {"${NETCORENOC_POSTGRES_IMAGE:-netcorenoc-postgres:18.7}"}


# --- install.sh -----------------------------------------------------------------------------

_CURL = """#!/bin/sh
for arg; do case $prev in -o) out=$arg ;; esac; prev=$arg; url=$arg; done
case $url in
  */releases/latest) cp "$FAKE/release.json" "$out" ;;
  */commits/main) printf 0123456789abcdef >"$out" ;;
  *.tar.gz | */tar.gz/*) cp "$FAKE/src.tar.gz" "$out" ;;
  */SHA256SUMS) cp "$FAKE/SHA256SUMS" "$out" ;;
  *) exit 22 ;;
esac
"""


def _bootstrap(
    tmp_path: Path, *, version: str = "", gh: str = ""
) -> subprocess.CompletedProcess[str]:
    """install.sh against a release served from this folder, its installer a stub that says so."""
    fake, tools = tmp_path / "fake", tmp_path / "bin"
    if not fake.exists():
        source = tmp_path / "netcorenoc-9.9.9"
        (source / "deploy/install").mkdir(parents=True)
        (source / "deploy/install/netcorenoc-install").write_text('echo "installer: $*"\n')
        fake.mkdir()
        tools.mkdir()
        subprocess.run(
            ["tar", "-czf", str(fake / "src.tar.gz"), "-C", str(tmp_path), source.name], check=True
        )
        digest = hashlib.sha256((fake / "src.tar.gz").read_bytes()).hexdigest()
        (fake / "SHA256SUMS").write_text(f"{digest}  netcorenoc-9.9.9-src.tar.gz\n")
        (fake / "release.json").write_text('{\n  "tag_name": "v9.9.9",\n}\n')
        (tools / "curl").write_text(_CURL)
    (tools / "gh").write_text(f"#!/bin/sh\n{gh or 'exit 1'}\n")
    for tool in tools.iterdir():
        tool.chmod(0o755)
    scratch = tmp_path / "scratch"
    scratch.mkdir(exist_ok=True)
    env = os.environ | {
        "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}",
        "FAKE": str(fake),
        "NETCORENOC_DIR": str(tmp_path / "installed"),
        "NETCORENOC_VERSION": version,
        "TMPDIR": str(scratch),
    }
    return subprocess.run(
        ["sh", str(ROOT / "install.sh"), "--yes"],
        capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, timeout=60,
        start_new_session=True,
    )  # fmt: skip


def test_the_bootstrap_checks_the_release_and_who_built_it(tmp_path: Path) -> None:
    said = _bootstrap(tmp_path)  # with no terminal, as cloud-init runs it
    assert said.returncode == 0, said.stderr
    assert "checked: SHA-256" in said.stdout and "installer: --dir" in said.stdout
    assert list((tmp_path / "scratch").iterdir()) == [], "the download is not left in /tmp"
    assert "gh attestation verify netcorenoc-9.9.9-src.tar.gz --repo" in said.stdout
    # Signed in to GitHub's CLI: what it answers decides.
    signed = _bootstrap(tmp_path, gh=f'echo "$*" >>{tmp_path}/gh.txt')
    assert signed.returncode == 0 and "built and signed by leonardoSaaads" in signed.stdout
    asked = (tmp_path / "gh.txt").read_text()
    assert "--signer-workflow leonardoSaaads/NetCoreNOC/.github/workflows/release.yml" in asked
    forged = _bootstrap(tmp_path, gh='[ "$1" = auth ]')
    assert forged.returncode == 1 and "was not signed by" in forged.stderr
    assert "installer:" not in forged.stdout
    # A host that cannot reach the signature gets the same refusal, not an accusation.
    assert "or this host cannot reach" in forged.stderr and "sigstore.dev" in forged.stderr
    (tmp_path / "fake/SHA256SUMS").write_text(f"{'0' * 64}  netcorenoc-9.9.9-src.tar.gz\n")
    changed = _bootstrap(tmp_path)
    assert changed.returncode == 1 and "does not match its SHA256SUMS" in changed.stderr


def test_a_commit_over_a_release_does_not_keep_its_images(tmp_path: Path) -> None:
    assert _bootstrap(tmp_path).returncode == 0
    images = tmp_path / "installed/deploy/images.env"
    images.write_text(release_build.images_env(IMAGE, POSTGRES))
    said = _bootstrap(tmp_path, version="main")
    assert said.returncode == 0 and "not a release" in said.stdout, said.stderr
    assert not images.exists()

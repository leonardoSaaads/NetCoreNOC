"""Write the files a release attaches, from the images already published (ADR #569).

    python tools/release_build.py --image REF@sha256:… --postgres-image REF@sha256:… --out dist

Into `--out`: the Helm chart with the appliance's digest in its values, the source archive the
installer fetches with both digests in `deploy/images.env`, `install.sh`, and `SHA256SUMS` over
everything there (the wheel, the sdist and the SBOMs the workflow put in it included). So whoever
installs a release runs the images its workflow built and tested, and none is built on the server.

`helm` is found on the PATH. The source is the commit checked out (`git archive HEAD`): a change
not committed is not in it.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import subprocess  # nosec B404 - git and helm, a fixed argv, no shell
import tempfile
from pathlib import Path

import release_check

ROOT = Path(__file__).resolve().parent.parent
CHART = ROOT / "deploy" / "helm" / "netcorenoc"
IMAGES_ENV = "deploy/images.env"
#: `registry/name:tag@sha256:…`: the tag is for the reader, the digest is what runs.
_REFERENCE = re.compile(
    r"(?P<name>[a-z0-9][a-z0-9._:/-]*/[a-z0-9._-]+):[\w.-]+@(?P<digest>sha256:[0-9a-f]{64})"
)
_DIGEST_VALUE = re.compile(r'^( {2}digest: )""', re.MULTILINE)
_REPOSITORY_VALUE = re.compile(r"^( {2}repository: )\S+", re.MULTILINE)


def reference(text: str) -> str:
    """An image by name, tag and digest; anything less is refused: a tag alone can be moved."""
    if not _REFERENCE.fullmatch(text):
        raise argparse.ArgumentTypeError(f"{text!r} is not registry/name:tag@sha256:…")
    return text


def images_env(image: str, postgres_image: str) -> str:
    """What the installer and Compose read (`deploy/install/lib/release.sh`, docker-compose.yml)."""
    return (
        "# This release's images, by digest, written when it was built (ADR #569). The installer\n"
        "# pulls them instead of building; docs/install.md says how to check who built them.\n"
        f"NETCORENOC_IMAGE={image}\n"
        f"NETCORENOC_POSTGRES_IMAGE={postgres_image}\n"
    )


def stamped_values(values: str, image: str) -> str:
    """The chart's `values.yaml` naming the published image by digest."""
    parts = _REFERENCE.fullmatch(image)
    if parts is None:
        raise ValueError(f"not an image by digest: {image}")
    for pattern, value in (
        (_REPOSITORY_VALUE, parts["name"]),
        (_DIGEST_VALUE, f'"{parts["digest"]}"'),
    ):
        values, found = pattern.subn(rf"\g<1>{value}", values, count=1)
        if not found:
            raise ValueError(f"values.yaml has no line for {pattern.pattern}")
    return values


def package_chart(image: str, out: Path) -> None:
    with tempfile.TemporaryDirectory() as work:
        chart = Path(work) / "netcorenoc"
        shutil.copytree(CHART, chart)
        values = chart / "values.yaml"
        values.write_text(stamped_values(values.read_text(encoding="utf-8"), image), "utf-8")
        subprocess.run(["helm", "package", str(chart), "-d", str(out)], check=True)  # nosec B603 B607


def source_archive(version: str, env: str, out: Path) -> Path:
    prefix = f"netcorenoc-{version}"
    archive = out / f"{prefix}-src.tar.gz"
    subprocess.run(  # nosec B603 B607
        [
            "git", "archive", "--format=tar.gz", f"--prefix={prefix}/",
            f"--add-virtual-file={prefix}/{IMAGES_ENV}:{env}", "-o", str(archive), "HEAD",
        ],
        cwd=ROOT,
        check=True,
    )  # fmt: skip
    return archive


def checksums(out: Path) -> str:
    """`sha256sum` lines for every file of the release but this one."""
    files = sorted(p for p in out.iterdir() if p.is_file() and p.name != "SHA256SUMS")
    return "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in files)


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("--image", type=reference, required=True)
    parser.add_argument("--postgres-image", type=reference, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    version = release_check.package_version()
    package_chart(args.image, out)
    source_archive(version, images_env(args.image, args.postgres_image), out)
    shutil.copy2(ROOT / "install.sh", out)
    (out / "SHA256SUMS").write_text(checksums(out), encoding="utf-8")
    print(f"{version}: {', '.join(sorted(p.name for p in out.iterdir()))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

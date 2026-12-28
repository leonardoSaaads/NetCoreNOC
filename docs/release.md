# Releasing a version

What a release is, the steps for the maintainer, and the repository's settings that protect it
([decision #569](adr/0569-a-release-publishes-signed-images-and-installs-them-by-digest.md)). To
**install** or **verify** one: [`install.md`](install.md#verifying-a-release).

## What a release publishes

| Where | What |
|---|---|
| `ghcr.io/leonardosaaads/netcorenoc:X.Y.Z` | the appliance's image, amd64 and arm64 |
| `ghcr.io/leonardosaaads/netcorenoc-postgres:X.Y.Z` | PostgreSQL's image, amd64 and arm64 |
| `oci://ghcr.io/leonardosaaads/charts/netcorenoc`, version `X.Y.Z` | the Helm chart, holding the appliance's digest |
| the [GitHub Release](https://github.com/leonardoSaaads/NetCoreNOC/releases) `vX.Y.Z` | the source archive the installer fetches (holding both digests), `install.sh`, the chart, the wheel and sdist, four SBOMs (SPDX), `SHA256SUMS` |

Each is signed: GitHub's artifact attestation, a certificate issued to that one run, naming the
workflow, the repository and the commit. There is no key to keep. There is no `latest` tag either:
the installer finds the newest release itself, and a tag that moves would migrate a database nobody
asked to upgrade.

## Steps

1. **Prepare it in a pull request**: the version in `pyproject.toml`, `src/netcorenoc/__init__.py` and
   `deploy/helm/netcorenoc/Chart.yaml` (`version`, `appVersion`), `make lock`, the section in
   `CHANGELOG.md` — its text becomes the release's notes — and the detail in
   [`docs/changelog/`](changelog/), `MIGRATION.md`, and the versions `README.md` and `docs/install.md`
   name (a test finds them; `tests/repo/test_architecture.py` states the version too, on purpose).
   `make release-check` says whether the files agree. If the pull request
   changes what a release is made of, the `Release` workflow **rehearses** it on both processors,
   publishing nothing.
2. **Merge it, and wait for CI on `main`** to pass.
3. **Tag that commit**, from an updated `main`:

   ```sh
   git switch main && git pull --ff-only
   git tag -a v0.34.0 -m "v0.34.0 — hear the silence, know whom it reaches"
   git push origin v0.34.0
   ```

4. **Follow the [`Release` workflow](https://github.com/leonardoSaaads/NetCoreNOC/actions/workflows/release.yml)**:
   it checks the tag, builds, signs, installs the release on two clean machines, and only then
   publishes it.
5. **If `verify` stops with *cannot be pulled without an account***, GitHub made a new package private.
   The three of 0.31.0 were public from their first push; one with a new name may not be. For each —
   [`netcorenoc`](https://github.com/users/leonardoSaaads/packages/container/netcorenoc/settings),
   [`netcorenoc-postgres`](https://github.com/users/leonardoSaaads/packages/container/netcorenoc-postgres/settings),
   [`charts/netcorenoc`](https://github.com/users/leonardoSaaads/packages/container/charts%2Fnetcorenoc/settings)
   — *Danger Zone → Change visibility → Public*. Then *Re-run failed jobs*.
6. **Try it as anyone would**, on a machine that never had it: the command in the
   [`README.md`](../README.md), then `gh attestation verify` ([how](install.md#verifying-a-release)).

**When it fails.** Before `publish`, nobody was told of the release: re-run the failed job when the
cause was outside (a registry, a runner). When the cause is in the code, fix it on `main` and release
the next patch version: a published tag is never moved, and an image pushed by the failed run stays
unannounced.

**Rehearse by hand**, on a Linux machine you can throw away (it installs what it builds):

```sh
tools/release_rehearse.sh      # Docker with buildx, git, Helm and Python 3.11 or newer
```

## The repository's settings

Files cannot set these; whoever administers the repository does, once.

| Setting | Where | Why |
|---|---|---|
| **`main` protected** | Settings → Rules → Rulesets → *New ruleset → Import a ruleset* → [`.github/rulesets/main.json`](../.github/rulesets/main.json) | every change by pull request with CI's seven checks green, no force-push, no deletion. No approval is required while there is one maintainer, who could not give it to themselves; with a second, set *Required approvals* to 1 and *Require review from Code Owners* ([`.github/CODEOWNERS`](../.github/CODEOWNERS)) |
| **release tags fixed** | the same, [`.github/rulesets/release-tags.json`](../.github/rulesets/release-tags.json) | a `v*` tag is never moved or deleted |
| **Immutable releases** | Settings → General → Releases | a published release's files and tag cannot be changed, by anyone |
| **Private vulnerability reporting** | Settings → Advanced Security | the first channel of [`SECURITY.md`](../SECURITY.md) |
| **Dependabot alerts and security updates** | Settings → Advanced Security | a fix for a vulnerable dependency arrives at once, alone; without it only the weekly update runs ([`.github/dependabot.yml`](../.github/dependabot.yml)) |
| **Actions pinned by SHA** | Settings → Actions → General → *Require actions to be pinned to a full-length commit SHA* | what a test checks in this repository, enforced by GitHub |

The checks `main` requires are the jobs of `.github/workflows/ci.yml`, by name: a test fails when one
is renamed without [`main.json`](../.github/rulesets/main.json), and the ruleset must then be imported
again.

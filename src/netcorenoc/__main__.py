"""Command-line entry point: ``python -m netcorenoc <command>``.

Subcommands:

- ``audit verify`` — walk the audit hash chain and report the first broken link.
- ``audit export`` — emit the audit log as NDJSON plus the final chain hash.
- ``dataset bias`` — the feedback-dataset bias report (v0.8.0). **Deterministic**, so it doubles
  as a `make qa` guard: run over a fixture with its output compared byte-for-byte, it goes red the
  day capture changes shape. Emits aggregates only.
- ``dataset stats`` — what capture currently costs, in rows.
- ``dataset agreement`` — **how well the champion already agrees with the operators** (v0.9.0),
  conditioned by bag size, storm, mixed-versus-uniform, scope, operator and capture provenance.
  A sibling subcommand rather than a section of ``dataset bias`` (DECISIONS #115): the two reports
  answer different questions, each is a byte-for-byte gate, and a gate should go red for one reason.
  Deterministic, aggregates only, and it trains nothing.
- ``dataset shadow`` — **the shadow-mode report** (v0.9.0): the sufficiency verdict first, then
  both label-derivation policies, partition-level over/under-merge against the human verdicts,
  bag-level calibration, the admission filter run against the champion too, and the
  training/serving skew rate. Deterministic; it re-derives offline and **fits nothing**.
- ``backup <file>`` — a consistent copy of the live schema, taken while the appliance runs, with
  ``pg_dump`` in its custom format and checked by reading it back with ``pg_restore --list``
  (v0.28.0; PostgreSQL since v0.31.0).
- ``availability record <kind>`` — record a backup, base backup, restore drill or key check that
  ran outside the appliance, so Config → Availability can say how old the last good one is
  (ADR #540). Append-only, audited by who ran it.
- ``availability check-key secret|secrets <file>`` — whether the copy of a key file kept apart from
  the database still opens it; exit status 0 only when it does (ADR #540).
- ``admin reset-password <username>`` — a new one-time password for an account whose owner
  forgot theirs (v0.28.0). Needs the database's credentials, so it needs the host: the same trust
  boundary the bootstrap admin already rests on (DECISIONS #234). Audited, and every session is
  revoked.
- ``admin reset-two-factor <username>`` — forget an account's authenticator (ADR #482), for the
  only admin who lost both the phone and the recovery codes. Audited; every session is revoked and
  the next sign-in enrols a new authenticator.
- ``admin rekey [--status]`` — after a key rotation, re-seal what the previous key sealed and
  checkpoint the audit log; ``--status`` only says what still needs the previous key (ADR #544).
- ``db status`` and ``db migrate`` — the server and the schema's version and size; create the schema
  and apply pending migrations (``make migrate``) (ADR #452).
- ``search run <id>`` — one site search, to its end: a Kubernetes Job's command (ADR #558).
- ``openapi [--output FILE]`` — the OpenAPI schema `/api/openapi.json` serves, written with no
  database, no network and no token, for a code generator (ADR #535).

Every command but ``openapi`` and ``proxy`` reads the appliance's ``NETCORENOC_DATABASE_URL`` (and
``_DB_SCHEMA``, ``_DATABASE_PASSWORD_FILE``) and refuses when the schema is not there (v0.28.0):
connecting to an empty one would *create* it, and ``audit verify`` would then report a chain that
was not the appliance's as OK. Only ``db migrate`` creates it. None takes
the instance lock, so each runs beside the appliance.

The trap correlator itself still runs via ``python -m netcorenoc.main`` (unchanged).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

from netcorenoc.crosscutting.auditing import audit
from netcorenoc.crosscutting.process.settings import Settings
from netcorenoc.crosscutting.sealing import secretbox
from netcorenoc.crosscutting.sealing.vault import VaultError
from netcorenoc.engine.correlate import scoring
from netcorenoc.engine.dataset import seal
from netcorenoc.engine.evaluation import promotion
from netcorenoc.engine.model import model_version
from netcorenoc.engine.operate import rekey
from netcorenoc.engine.report import (
    agreement,
    agreement_report,
    bias,
    bias_report,
    shadow_render,
    shadow_report,
)
from netcorenoc.store.cli.account import _reset_password, _reset_two_factor
from netcorenoc.store.cli.database import (
    _backup,
    _db_migrate,
    _db_status,
    _key,
    _open,
    _settings,
)


async def _verify(settings: Settings) -> int:
    _key(settings)  # the seals are checked with the appliance's key (ADR #453)
    store = await _open(settings)
    try:
        result = await audit.verify_chain(store)
    finally:
        await store.close()
    print(result.render())
    return 0 if result.ok else 1


async def _rekey(settings: Settings, *, status_only: bool) -> int:
    """``admin rekey [--status]`` (ADR #544): both key files loaded as the appliance loads them —
    refused, never created, when missing — then the report. Exit status 0 once nothing sealed
    needs a previous key (always, for ``--status``)."""
    _key(settings)
    if not settings.secrets_key_path.exists():
        print(f"no secrets key at {settings.secrets_key_path}: run this beside the appliance")
        return 2
    try:
        secretbox.install(settings.secrets_key_path, secret_key=settings.secret_key_path)
    except VaultError as exc:
        print(exc, file=sys.stderr)
        return 2
    store = await _open(settings)
    try:
        report = await (rekey.status(store) if status_only else rekey.rekey(store))
    except rekey.RekeyError as exc:
        print(exc, file=sys.stderr)
        return 1
    finally:
        await store.close()
    print(report.render())
    return 0 if report.done or status_only else 1


async def _bias(settings: Settings) -> int:
    """The bias report. A CLI subcommand rather than a route: it adds no HTTP surface to the
    dataset's scope bypass, and — the stronger reason — a deterministic CLI report can be a
    guard, which no UI card could ever be."""
    store = await _open(settings)
    try:
        async with store.lock:
            measurements = await bias.collect(store)
    finally:
        await store.close()
    print(bias_report.render(measurements), end="")
    return 0


async def _agreement(settings: Settings) -> int:
    """The champion-agreement report — v0.9.0's primary deliverable, and it needs no model.

    Same posture as `_bias`: no HTTP surface over a scope bypass, and a deterministic CLI report
    that `make qa` can compare byte-for-byte.
    """
    store = await _open(settings)
    try:
        async with store.lock:
            measurements = await agreement.collect(store)
    finally:
        await store.close()
    print(agreement_report.render(measurements), end="")
    return 0


async def _shadow(settings: Settings) -> int:
    """The shadow-mode report. Same posture as `_bias` and `_agreement`: no HTTP surface over a
    scope bypass, and a deterministic CLI report `make qa` can compare byte-for-byte.

    **It fits nothing.** The report re-derives the challenger's opinion offline from stored
    features and from the coefficients a training run recorded; training happens in the engine's
    slow loop, and a report that trained would be a report whose numbers changed when it was read.
    """
    store = await _open(settings)
    try:
        async with store.lock:
            measurements = await shadow_report.collect(store)
    finally:
        await store.close()
    print(shadow_render.render(measurements), end="")
    return 0


async def _dataset_stats(settings: Settings) -> int:
    """What capture costs, in rows. Zero-config means the default is good, not that the operator
    is blind about what the appliance is storing."""
    store = await _open(settings)
    try:
        async with store.lock:
            stats = await store.dataset_stats()
    finally:
        await store.close()
    for key in sorted(stats):
        print(f"{key:<32} {stats[key]}")
    window = stats.get("sink_window_days")
    if window is not None:
        print()
        print(f"The sink currently spans {window} days of traffic.")
        print("This is the window in which a label can still find its pairs. It is set by")
        print("whichever bound binds FIRST — the row cap or the age limit — and at most")
        print("traffic rates that is the ROW CAP, not the configured retention in days.")
    return 0


async def _promotion_list(settings: Settings) -> int:
    """**What has this appliance been asked to deploy, and why was it refused?**

    The read half of the promotion surface, as a CLI rather than a screen (DECISIONS #163). Every
    decision, refusals included — a table of successes answers the smaller question.
    """
    store = await _open(settings)
    try:
        async with store.lock:
            rows = await store.list_promotions(50)
            versions = await store.list_model_versions(50)
            summary = await seal.summary(store)
    finally:
        await store.close()

    # §4.3(4): printed beside every holdout number this project ever publishes.
    print(f"sealed-holdout query count: {summary.query_count}")
    print(f"ratified plan in force:     {promotion.RATIFIED_PLAN_SHA256}")
    print()
    print(f"model versions ({len(versions)}):")
    for row in versions:
        active = " ACTIVE" if row.get("active") else ""
        run = row["challenger_run_id"] or "-"
        print(f"  [{row['id']}] {row['kind']:<10} run={run:<4} {row['params_hash'][:16]}…{active}")
    print()
    print(f"promotion decisions ({len(rows)}):")
    if not rows:
        print("  (none — nothing has been proposed)")
    for row in rows:
        print(
            f"  [{row['id']}] {row['outcome']:<8} {row['verdict']:<22} "
            f"model={row['model_version_id']} by={row['approved_by']} "
            f"queries={row['query_count']}"
        )
        if row["refusal_reason"]:
            for line in str(row["refusal_reason"]).splitlines():
                print(f"        {line}")
    return 0


async def _promotion_register(
    settings: Settings, kind: str, params: str, run_id: int | None
) -> int:
    """Register an artefact. **Registering is not promoting**, and nothing here moves a pointer.

    The document is validated by the same per-kind validator the load path uses, so a payload that
    would be refused at load is refused at registration too — one validator, not two that could
    disagree.
    """
    try:
        model_version.validate_document(kind, scoring.CONTRACT_VERSION, params)
    except model_version.ModelPayloadError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    store = await _open(settings)
    try:
        async with store.lock:
            new_id = await store.insert_model_version(
                kind=kind,
                contract_version=scoring.CONTRACT_VERSION,
                params_document=params,
                params_hash=model_version.params_hash(kind, scoring.CONTRACT_VERSION, params),
                challenger_run_id=run_id,
                created_by="cli",
                created_at=time.time(),
                note="registered from the CLI",
            )
            await store.commit()
    finally:
        await store.close()
    print(f"registered model version {new_id} ({kind})")
    print("This is an ARTEFACT, not a promotion. Nothing is running it, and nothing will until an")
    print("admin proposes it through POST /api/promotion and the server's verdict permits it.")
    return 0


async def _export(settings: Settings) -> int:
    store = await _open(settings)
    try:
        lines, final_hash = await audit.export_ndjson(store)
    finally:
        await store.close()
    for line in lines:
        print(line)
    print(f"# final_chain_hash {final_hash}", file=sys.stderr)
    return 0


def _openapi(output: str | None) -> int:
    """The schema, as `/api/openapi.json` serves it — built from the routes alone (ADR #535)."""
    from netcorenoc.api.app import openapi_document

    text = json.dumps(openapi_document(), indent=2) + "\n"
    if output is None:
        sys.stdout.write(text)
    else:
        Path(output).write_text(text, encoding="utf-8")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="netcorenoc",
        description="NetCoreNOC's command line. See `netcorenoc COMMAND --help` for each one.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    audit_parser = sub.add_parser("audit", help="audit-log tooling")
    audit_sub = audit_parser.add_subparsers(dest="audit_command", required=True)
    audit_sub.add_parser("verify", help="verify the audit hash chain")
    audit_sub.add_parser("export", help="export the audit log as NDJSON")
    dataset_parser = sub.add_parser("dataset", help="feedback-dataset tooling (v0.8.0)")
    dataset_sub = dataset_parser.add_subparsers(dest="dataset_command", required=True)
    dataset_sub.add_parser("bias", help="the bias report (aggregates only, deterministic)")
    dataset_sub.add_parser("stats", help="what capture currently costs, in rows")
    dataset_sub.add_parser(
        "agreement", help="how well the champion already agrees with the operators (v0.9.0)"
    )
    dataset_sub.add_parser(
        "shadow", help="the shadow-mode report: sufficiency, both policies, skew (v0.9.0)"
    )
    promotion_parser = sub.add_parser("promotion", help="champion/challenger tooling (v0.11.0)")
    promotion_sub = promotion_parser.add_subparsers(dest="promotion_command", required=True)
    promotion_sub.add_parser(
        "list", help="what has been proposed and why each was refused (refusals included)"
    )
    register = promotion_sub.add_parser(
        "register", help="register a model version — an ARTEFACT, never a promotion"
    )
    register.add_argument("--kind", required=True, choices=sorted(model_version.SUPPORTED_KINDS))
    register.add_argument("--params", required=True, help="the parameter document, as JSON")
    register.add_argument("--challenger-run", type=int, default=None)
    backup = sub.add_parser("backup", help="dump the live database safely (pg_dump)")
    backup.add_argument("target", help="the new file to write; never overwritten")
    avail = sub.add_parser("availability", help="record backups and drills; check a key (#540)")
    avail_sub = avail.add_subparsers(dest="availability_command", required=True)
    rec = avail_sub.add_parser("record", help="record a backup, restore drill or key check")
    rec.add_argument("kind", choices=["backup", "base-backup", "restore-drill", "key-check"])
    rec.add_argument("--tool", required=True, help="what ran it: pg_basebackup, pgbackrest, ...")
    rec.add_argument("--started", help="epoch seconds or ISO 8601 with offset")
    rec.add_argument("--finished", help="epoch seconds or ISO 8601 (default: now)")
    rec.add_argument("--took", type=float, default=0.0, help="seconds, when --started is absent")
    rec.add_argument("--bytes", type=int, default=None, help="its size, when it has one")
    rec.add_argument("--failed", action="store_true", help="it ran and did not succeed")
    rec.add_argument("--detail", default="", help="one line: where it went, what was restored")
    key = avail_sub.add_parser("check-key", help="does this key file open this database?")
    key.add_argument("which", choices=["secret", "secrets"], help="secret.key or secrets.key")
    key.add_argument("path", help="the copy kept apart from the database")
    db_parser = sub.add_parser("db", help="the PostgreSQL database")
    db_sub = db_parser.add_subparsers(dest="db_command", required=True)
    db_sub.add_parser("status", help="the server, and the schema's version and size")
    db_sub.add_parser("migrate", help="create the schema and apply pending migrations")
    admin_parser = sub.add_parser("admin", help="account recovery and key rotation")
    admin_sub = admin_parser.add_subparsers(dest="admin_command", required=True)
    reset = admin_sub.add_parser(
        "reset-password", help="print a one-time password for an account (audited)"
    )
    reset.add_argument("username")
    forget = admin_sub.add_parser(
        "reset-two-factor", help="forget an account's authenticator; it enrols again (audited)"
    )
    forget.add_argument("username")
    rekey_parser = admin_sub.add_parser(
        "rekey", help="after a key rotation, re-seal what the previous key sealed (audited)"
    )
    rekey_parser.add_argument("--status", action="store_true", help="only count; write nothing")
    search_sub = sub.add_parser("search", help="the site search").add_subparsers(required=True)
    search_run = search_sub.add_parser("run", help="run one search to its end (a Job's command)")
    search_run.add_argument("run_id", type=int)
    schema = sub.add_parser("openapi", help="write the OpenAPI schema; no database, no token")
    schema.add_argument("--output", help="the file to write (default: standard output)")
    sub.add_parser(
        "proxy",
        help="a broker's remote proxy: receive here, forward to the server (see netcorenoc-proxy)",
        add_help=False,
    )
    given = sys.argv[1:] if argv is None else argv
    if given[:1] == ["proxy"]:
        # ADR #512: the proxy's own command line, which needs no database — it runs in the
        # customer's network, and the same code ships alone as `netcorenoc-proxy.pyz`.
        from netcorenoc.proxy import cli as proxy_cli

        return proxy_cli.main(given[1:])
    args = parser.parse_args(argv)
    if args.command == "openapi":
        return _openapi(args.output)

    settings = _settings()
    if args.command == "audit":
        if args.audit_command == "verify":
            return asyncio.run(_verify(settings))
        if args.audit_command == "export":
            return asyncio.run(_export(settings))
    if args.command == "dataset":
        if args.dataset_command == "bias":
            return asyncio.run(_bias(settings))
        if args.dataset_command == "stats":
            return asyncio.run(_dataset_stats(settings))
        if args.dataset_command == "agreement":
            return asyncio.run(_agreement(settings))
        if args.dataset_command == "shadow":
            return asyncio.run(_shadow(settings))
    if args.command == "promotion":
        if args.promotion_command == "list":
            return asyncio.run(_promotion_list(settings))
        if args.promotion_command == "register":
            return asyncio.run(
                _promotion_register(settings, args.kind, args.params, args.challenger_run)
            )
    if args.command == "search":
        from netcorenoc.engine.model import search_job

        return search_job.main(settings, args.run_id)
    if args.command == "backup":
        return _backup(settings, args.target)
    if args.command == "availability":
        from netcorenoc.store.cli import availability as availability_cli

        if args.availability_command == "record":
            print(f"recorded {args.kind} #{availability_cli.run_record(settings, args)}")
            return 0
        ok, message = asyncio.run(availability_cli.check_key(settings, Path(args.path), args.which))
        print(message, file=sys.stdout if ok else sys.stderr)
        return 0 if ok else 1
    if args.command == "db":
        if args.db_command == "status":
            return asyncio.run(_db_status(settings))
        if args.db_command == "migrate":
            return asyncio.run(_db_migrate(settings))
    if args.command == "admin" and args.admin_command == "reset-password":
        return asyncio.run(_reset_password(settings, args.username))
    if args.command == "admin" and args.admin_command == "reset-two-factor":
        return asyncio.run(_reset_two_factor(settings, args.username))
    if args.command == "admin" and args.admin_command == "rekey":
        return asyncio.run(_rekey(settings, status_only=args.status))
    parser.error("unknown command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

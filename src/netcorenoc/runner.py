"""The process runner: wire everything together and supervise it.

This module is the **process entry point**, not the domain. It opens the store, starts the
receiver, builds the `Engine`, builds the HTTP application, and supervises the long-lived tasks
until shutdown.

That distinction is the point of the v0.7.3 separation. `MODULE-ARCHITECTURE.md` §1 recorded one
genuine layer violation — `main.py` importing `netcorenoc.api` — because `main.py` was the `Engine`
(domain) *and* the thing that builds the HTTP server, in one module. The entry point may
legitimately reach up into `http`; **the `Engine` may not**. Splitting them resolves the violation
structurally; `test_layers.py::test_the_engine_does_not_import_the_http_layer` holds the line.

Shutdown is graceful and bounded (§A.5): stop accepting datagrams, cancel the tasks, drain what is
still queued within a deadline, run one final maintenance pass, close the store. The audit chain
only advances on commit, so an interrupted drain leaves it consistent.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import asdict
from typing import Any

import uvicorn

from netcorenoc.api import QuietServer, create_app
from netcorenoc.api.agents import agent_runtime
from netcorenoc.crosscutting import shaping
from netcorenoc.crosscutting.identity import administration
from netcorenoc.crosscutting.process import posture
from netcorenoc.crosscutting.process.kube import Kube
from netcorenoc.crosscutting.process.runtime import RuntimeConfig
from netcorenoc.crosscutting.process.settings import (
    ENV_PREFIX,
    Settings,
    SettingsError,
    redact_url,
)
from netcorenoc.crosscutting.process.supervisor import Supervisor as Supervisor
from netcorenoc.crosscutting.sealing import secretbox, vault
from netcorenoc.engine.integrations import outbox
from netcorenoc.engine.noc import case_loop, probe, runbook, samples
from netcorenoc.engine.operate import (
    listening,
    pipeline,
    pods,
    snmp_gate,
    spoolstart,
    takeover,
    watchdog,
)
from netcorenoc.engine.operate.availability import Availability
from netcorenoc.engine.operate.availdb import CloudNativePG
from netcorenoc.engine.operate.deadline import KPI_KEY, Kpi
from netcorenoc.engine.operate.engine import Engine
from netcorenoc.engine.operate.intake import SpoolFeed
from netcorenoc.engine.operate.resources import ResourceSampler
from netcorenoc.ingest.pipeline import process as ingest_process
from netcorenoc.ingest.pipeline.process import IngestProcess
from netcorenoc.ingest.wire import snmpconf
from netcorenoc.ingest.wire.receiver import (
    QueueItem,
    ReceiverStats,
    TrapReceiver,
    parse_allowlist,
    start_receiver,
)
from netcorenoc.store import OPEN_ERRORS, STORAGE_ERRORS, Store, StoreRefusedError
from netcorenoc.store.cli.database import store_for

log = logging.getLogger("netcorenoc")

QUEUE_SIZE = 100_000  # the in-process receiver's queue: without a spool it is the only buffer
SHUTDOWN_DRAIN_S = 5.0  # bounded deadline to drain queued traps on graceful shutdown (§A.5)


class HttpServerStartError(RuntimeError):
    """The HTTP server could not start. Raised as an ordinary exception, deliberately (F66).

    uvicorn calls ``sys.exit(STARTUP_FAILURE)`` when it cannot bind, and ``SystemExit`` is a
    ``BaseException``: asyncio re-raises it out of ``run_until_complete`` rather than storing it on
    the task, so the ``run()`` coroutine is never resumed and **every one of its ``finally`` blocks
    is skipped** — including the store close. Under SQLite the interpreter then blocked forever in
    ``threading._shutdown`` waiting on the driver's non-daemon connection thread, which is what
    "the appliance hangs when port 8080 is already in use" actually was; under PostgreSQL the
    server holds the instance lock until it notices the connection is gone.

    Converting it here puts the failure back on the path every other startup error takes: it
    propagates through ``asyncio.gather``, the cleanup runs, the store closes, the process exits
    non-zero, and a supervisor restarts it.
    """


async def _serve_http(server: QuietServer, url: str) -> None:
    """Run the HTTP server, and treat "it never started" as the failure it is.

    The second half matters as much as the first: a uvicorn that logs a bind error and *returns*
    would otherwise leave an appliance that ingests traps and serves no console, unnoticed.
    """
    try:  # ADR #542: the port the standby's probes answered on, when there were any
        await server.serve(await takeover.release_probes())
    except SystemExit as exc:  # uvicorn's own startup failure, already logged by uvicorn
        raise HttpServerStartError(f"the HTTP server could not start on {url}") from exc
    if not server.started:
        raise HttpServerStartError(f"the HTTP server exited without starting on {url}")


def _check_allowlist(spec: str, *, stored: bool) -> None:
    """Refuse an unparseable allowlist by name, and say which of its two homes holds it (F69).

    The allowlist has two sources — the environment and an admin-saved `meta` row that overrides it
    — and an operator staring at a traceback cannot tell which one produced the bad value. The
    stored one is the awkward case, because the screen that would let them fix it is served by the
    appliance that will not start; so that branch says where the value is and how to clear it.
    """
    try:
        parse_allowlist(spec)
    except ValueError as exc:
        source = (
            "the stored trap allowlist, saved from the Settings screen by an admin running a "
            "version that did not validate it. Clear it and the environment default applies "
            'again:  psql "$NETCORENOC_DATABASE_URL" -c '
            "\"DELETE FROM ${NETCORENOC_DB_SCHEMA:-netcorenoc}.meta WHERE key='config.allowlist'\""
            if stored
            else f"{ENV_PREFIX}ALLOWLIST"
        )
        raise SettingsError(f"{source} is not usable: {exc}") from exc


LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "::ffff:127.0.0.1"}


def receiver_warnings(stats: ReceiverStats, allowlist: str) -> list[str]:
    """**A denied trap has to reach a human** (F68, DECISIONS #227).

    Measured, an allowlist that refused every source produced 0 log lines, 0 warnings and 0
    rendered counters, against a control that accepted all 8 traps — so an operator whose
    allowlist is wrong watched the appliance receive traffic and produce nothing, in silence. The
    `warnings` channel already exists, already reaches the banner above the work area on every
    screen, and is already how the *empty* allowlist is reported; a wrong one was quieter than no
    one at all.

    A **counter read**, not a log line per packet. Principle 4: this is evaluated where the other
    warnings are — per `/api/stats` request, off the trap path — and the receiver's own
    `datagram_received` is untouched.

    ## v0.16.4 (F107): the entry COUNT, not the entries

    This interpolated the allowlist verbatim. `stats.read` is a **viewer** capability and the
    warning list passes through no shaping at all, so a reader whose `/api/graph` is coarsened to
    `127.0.0.0/24` received the estate's real management prefixes in prose from the same session.
    Measured, with the control being `denied = 0`, where the string is absent.

    #227 already settled the identical question for the boot banner — *"the allowlist's entries are
    not printed; a count answers 'did it load what I set' without publishing the estate's
    addressing"* — and the same sentence decides this. An admin who may act on it reads the value
    on Settings, which is where the warning now points and which the bell links to.
    """
    if not stats.denied:
        return []
    entries = len([part for part in allowlist.split(",") if part.strip()])
    held = "1 entry" if entries == 1 else f"{entries} entries"
    return [
        f"{stats.denied} trap(s) refused: their source address is not in the trap allowlist "
        f"({held}; the value is on Settings). Denied datagrams are counted, never silently "
        f"dropped — if your equipment is behind NAT or a relay, the allowlist must name the "
        f"address the appliance actually sees."
    ]


def operator_warnings(allowlist: str, tls_enabled: bool, http_host: str) -> list[str]:
    """F6: persistent, admin-visible warnings about insecure deployment defaults."""
    warns: list[str] = []
    if not allowlist.strip():
        warns.append(posture.ALLOWLIST_EMPTY)
    if not tls_enabled and http_host not in LOOPBACK_HOSTS:
        warns.append(posture.CLEAR_TEXT_HTTP)
    return warns


async def run(settings: Settings) -> None:
    vault.install(settings.secret_key_path)
    secretbox.install(settings.secrets_key_path, secret_key=settings.secret_key_path)  # ADR #455
    store = store_for(
        settings, readers=settings.db_readers, owner_dsn=settings.database_owner_url or None
    )
    try:
        async with takeover.waiting(store, settings):  # ADR #542: a standby waits here
            await takeover.open_store(store, settings)
    except StoreRefusedError as exc:  # reachable, and not this appliance's to use
        await store.close()
        raise SettingsError(
            f"{ENV_PREFIX}DATABASE_URL={redact_url(settings.database_url)!r}: {exc}. "
            "See docs/troubleshoot.md."
        ) from exc
    except OPEN_ERRORS as exc:  # unreachable, refused, or absent
        # The driver's message names neither the setting nor where it looked (F69).
        await store.close()
        raise SettingsError(
            f"{ENV_PREFIX}DATABASE_URL={redact_url(settings.database_url)!r} could not be opened: "
            f"{type(exc).__name__}: {exc}. Check the host, the port, the role and its password, "
            f"and that the database exists. See docs/configure.md."
        ) from exc
    except BaseException:  # stopped while it waited as a standby: its connection is closed too
        await store.close()
        raise
    try:
        async with store.lock:
            await store.open_vault()
            await store.commit()
        await _serve(settings, store)
    finally:
        # Closed on every exit path (F66, DECISIONS #225): left open, it holds the instance lock.
        try:
            await store.close()
        finally:
            await takeover.linger()  # ADR #542: the receiver, until the traps' Service has moved


async def _serve(settings: Settings, store: Store) -> None:
    """Everything between an open store and a closed one. `run()` owns the store's lifetime."""
    community_key = await store.community_hmac_key()
    await store.commit()

    # Config precedence: admin-saved meta values override env defaults (DESIGN v0.2).
    saved_allow = await store.get_meta("config.allowlist")
    saved_ret = await store.get_meta("config.retention_days")
    effective_allowlist = saved_allow if saved_allow is not None else settings.allowlist
    effective_retention = float(saved_ret) if saved_ret is not None else settings.retention_days
    _check_allowlist(effective_allowlist, stored=saved_allow is not None)
    snmp_policy = snmpconf.stored_policy(await store.get_meta(snmpconf.META_KEY))
    broker_snmp = await snmp_gate.stored_broker_policies(store)  # ADR #525: each broker's own
    decoded = snmpconf.union(snmp_policy, broker_snmp.values())  # what any broker accepts

    transport: asyncio.DatagramTransport | IngestProcess
    receiver: TrapReceiver | IngestProcess
    feed: SpoolFeed | None = None
    queue: asyncio.Queue[QueueItem]
    if settings.ingest_processes and ingest_process.supported():
        # ADRs #449, #450: traps are received, decoded and spooled to disk in a process of their
        # own, on the socket bound here; the main process reads the spool and correlates.
        queue, feed, process = await spoolstart.start_spooled(
            store, settings, effective_allowlist, community_key, decoded
        )
        transport = receiver = process
    else:
        log.warning(
            "traps are received in the main process WITHOUT the spool (%sINGEST_PROCESSES=0): a "
            "trap that arrives while the queue is full is dropped. For development only.",
            ENV_PREFIX,
        )
        queue = asyncio.Queue(maxsize=QUEUE_SIZE)
        transport, receiver = await start_receiver(
            queue,
            settings.trap_host,
            settings.trap_port,
            effective_allowlist,
            community_key,
            decoded,
        )
    await takeover.lead()  # ADR #542: the receiver is bound, so the traps' Service may send here
    runtime = RuntimeConfig(
        allowlist=effective_allowlist,
        retention_days=effective_retention,
        on_allowlist_change=lambda nets: setattr(receiver, "networks", nets),
        snmp=snmp_policy,
        on_snmp_change=lambda accepted: setattr(receiver, "accepts", accepted),
        broker_snmp=broker_snmp,
        refusals=lambda: dict(receiver.reasons),
    )
    engine = Engine(store, queue)
    engine.audit_retention_days = settings.audit_retention_days
    engine.rearm_s = settings.rearm_s  # ADR #431
    # ADR #451: the KPI an admin saved overrides the environment's defaults.
    engine.deadlines.kpi = Kpi.from_document(
        await store.get_meta(KPI_KEY), Kpi(settings.kpi_target_s, settings.kpi_limit_s)
    )
    engine.dropped_provider = lambda: receiver.stats.dropped  # §5.6: traps no buffer could take
    if feed is not None:
        engine.feed = feed  # ADR #450: each batch commits the spool's cursor
    await engine.start()
    await takeover.take_over(store)  # ADR #542: what the previous leader left running is ended

    minted, existing_users = await samples.first_boot(store, time.time())  # #234, ADR #507
    await store.commit()
    if minted is not None:
        administration.print_banner(minted, recovery=existing_users > 0)

    # The host readings the health control draws (v0.16.5), sampled by a supervised loop: CPU is a
    # delta between two readings, and a series sampled only while somebody has the panel open would
    # be a graph of when people looked at it. The spool's filesystem is the storage that fills up
    # during a storm; the database's size is asked of the server (ADR #452).
    resources = ResourceSampler(path=str(settings.spool_path.parent), store=store)
    await resources.measure_database()
    resources.sample()  # one reading now, so CPU has a baseline to difference the next one against
    watch = Availability(engine, resources, database=CloudNativePG.from_settings(settings))

    # **D2's startup self-check** (v0.21.0), against the `tzdata` this image actually has rather
    # than the build machine's (F131: a list validated where it was written, not where it runs).
    # Silent on a healthy install; on an image with no time-zone database it is the one sentence
    # that explains why every window is being refused.
    timezone_warnings = shaping.timezone_selfcheck()
    for warning in timezone_warnings:
        log.warning("%s", warning)

    def receiver_stats() -> dict[str, Any]:
        return {"receiver": asdict(receiver.stats), "resources": resources.snapshot()}

    supervisor = Supervisor(transient=STORAGE_ERRORS)  # ADR #540: a failover is no defect
    leader = watchdog.Leader(store, settings.watchdog_s)  # ADR #542: heartbeat, step-down
    keeper = pods.Pods(store, Kube.from_environment(settings.kube_pods), leader.fresh)  # ADR #542

    app = create_app(
        engine,
        extra_stats=receiver_stats,
        tls_enabled=settings.tls_enabled,
        runtime=runtime,
        availability=watch,
        pods=keeper,
        warnings=lambda: (
            operator_warnings(runtime.allowlist, settings.tls_enabled, settings.http_host)
            + receiver_warnings(receiver.stats, runtime.allowlist)
            + engine.entity_cap_warnings()
            # ADRs #447, #451: a trap classified past the KPI limit, or one no buffer could take,
            # reaches the operator; so does a record the spool had to set aside (#450).
            + engine.deadlines.warnings(receiver.stats.dropped)
            + (receiver.warnings() if isinstance(receiver, IngestProcess) else [])
            + (feed.warnings() if feed is not None else [])
            + engine.db_error_warnings()
            + engine.scorer_warning_list()
            # v0.16.2 (DECISIONS #275): a situation nobody has touched for an hour while one of its
            # alarms is still on. The sweep no longer resolves those, so the operator is told.
            + engine.stale_situation_warnings()
            # v0.9.0: shadow mode degrades loudly. A training failure, an unreadable floor policy
            # or a truncated sample all reach the operator through the channel that already exists.
            + engine.shadow.warnings()
            + engine.capture.warnings()
            + list(store.integrity_warnings)
            # v0.21.0: a curated time zone this host cannot resolve, computed once above.
            + timezone_warnings
            + supervisor.warnings()
            + watch.warnings()
        ),
    )
    scheme = "https" if settings.tls_enabled else "http"
    server = QuietServer(
        uvicorn.Config(
            app,
            host=settings.http_host,
            port=settings.http_port,
            log_level="warning",
            ssl_certfile=settings.tls_cert or None,
            ssl_keyfile=settings.tls_key or None,
            server_header=False,  # ADR #535: no `server: uvicorn` — it helps a scanner, no caller
            # ADR #542: a Gateway's X-Forwarded-For, believed only from the proxies named.
            proxy_headers=bool(settings.proxies),
            forwarded_allow_ips=settings.proxies,
            # ADR #542: past the Gateway's 60 s idle timeout: the proxy closes an idle one first.
            timeout_keep_alive=75,
        )
    )
    url = f"{scheme}://{settings.http_host}:{settings.http_port}/"
    # **What an operator needs to know a boot did what they meant** (DECISIONS #227). The database
    # because it is the whole of the state (its password redacted); the allowlist because an empty
    # one accepts everything and a wrong one accepts nothing, and neither is visible from the
    # outside; the retention because it decides what is deleted. The allowlist's entries are not
    # printed — F9 records that the allowlist reveals security posture, and a count answers "did it
    # load what I set" without publishing the estate's addressing.
    log.info(
        "database %s, schema %s (version %d)",
        redact_url(settings.database_url),
        settings.db_schema,
        await store.schema_version(),
    )
    log.info(
        "trap allowlist: %s; operational retention %g day(s)",
        f"{len(parse_allowlist(effective_allowlist) or [])} network(s)"
        if effective_allowlist.strip()
        else "empty - every source is accepted",
        effective_retention,
    )
    # v0.28.0: which model groups the traps, and the re-arm window — the two answers an operator
    # otherwise had to sign in and open Settings to get, on the morning something grouped oddly.
    log.info(
        "grouping decided by %s; a repeat silent over %gs is a new occurrence",
        engine.decider_ref,
        settings.rearm_s,
    )
    log.info(
        "listening for traps on %s:%d/udp (%s)",
        settings.trap_host,
        settings.trap_port,
        snmpconf.describe(snmp_policy),
    )
    log.info("web UI and API on %s", url)

    async def run_engine() -> None:
        # ADR #450: every (re)start reads from the committed cursor, so a crash replays what was in
        # flight; a record that crashes the engine is set aside, unless the database did (#540).
        if feed is not None:
            await feed.rewind(*supervisor.cause("engine"))
        await engine.run()

    noc = {  # ADRs #457, #459, #463, #467: checks, cases, playbooks, agents; off the ingest path.
        "noc-checks": lambda: probe.check_loop(store, settings.noc_check_s),
        "noc-cases": lambda: case_loop.case_loop(store, runbook.automation),
        **agent_runtime.loops(store, engine, app),
        "integrations": lambda: outbox.outbox_loop(store),  # ADR #579: Telegram, Slack, on-call
        "broker-ports": lambda: listening.loop(engine, transport),  # ADR #494, beside them
        "availability": watch.loop,  # ADR #540
        "handoff": lambda: takeover.drain(store, engine),  # ADR #542: what a standby handed over
        "pods": keeper.loop,  # ADR #542: the role labels and the saved size, on Kubernetes
    }
    tasks = [
        asyncio.create_task(supervisor.run("engine", run_engine)),
        asyncio.create_task(
            supervisor.run(
                "maintenance",
                lambda: engine.maintenance_loop(lambda: runtime.retention_days),
            )
        ),
        asyncio.create_task(
            supervisor.run(
                "resources",
                lambda: pipeline.sample_loop(
                    resources, store, engine, received=lambda: receiver.stats.received
                ),
            )
        ),
        *(asyncio.create_task(supervisor.run(name, loop)) for name, loop in noc.items()),
        asyncio.create_task(leader.watch()),  # unsupervised: its StepDownError stops everything
        asyncio.create_task(_serve_http(server, url)),  # last: shielded, then `server.stop`ped
    ]
    try:
        await asyncio.gather(*tasks[:-1], asyncio.shield(tasks[-1]))  # ADR #476
    finally:
        await takeover.close_receiver(transport, settings)  # stop accepting new datagrams
        await server.stop(tasks[-1])
        for task in tasks:
            task.cancel()
        if feed is not None:
            await feed.stop()  # what is still on disk is classified at the next start
        # `return_exceptions=True` rather than suppressing `CancelledError` (F66). A task that ended
        # in an **exception** — uvicorn failing to bind — has it stored, and `gather` re-raises it
        # here: suppressing only `CancelledError` let it skip the bounded drain, the final
        # maintenance pass and the store close below. It still reaches the caller, from the `try`.
        await asyncio.gather(*tasks, return_exceptions=True)
        # Graceful shutdown (§A.5): drain the queued traps, then a last maintenance pass (profiler,
        # learned state). The audit chain advances only on commit, so a cut drain leaves it whole.
        # Not when stepping down (ADR #542): the spool keeps the traps, and the leader has them.
        if not store.instance_lost:
            await engine.drain(deadline_s=SHUTDOWN_DRAIN_S)
            await engine.maintenance(time.time(), runtime.retention_days)
        log.info("receiver stats: %s", receiver.stats)

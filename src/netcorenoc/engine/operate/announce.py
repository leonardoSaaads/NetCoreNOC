"""The lines a boot leaves in the log, for the person who has to know it did what they meant."""

from __future__ import annotations

import logging

from netcorenoc.crosscutting.process.settings import Settings, redact_url
from netcorenoc.ingest.wire import snmpconf
from netcorenoc.ingest.wire.receiver import parse_allowlist
from netcorenoc.store import Store

log = logging.getLogger("netcorenoc")


async def boot(
    store: Store,
    settings: Settings,
    allowlist: str,
    retention_days: float,
    decider: str,
    snmp: snmpconf.SnmpPolicy,
) -> None:
    """Log what this boot is running on, with no secret and no address of the estate."""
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
        f"{len(parse_allowlist(allowlist) or [])} network(s)"
        if allowlist.strip()
        else "empty - every source is accepted",
        retention_days,
    )
    # v0.28.0: which model groups the traps, and the re-arm window — the two answers an operator
    # otherwise had to sign in and open Settings to get, on the morning something grouped oddly.
    log.info(
        "grouping decided by %s; a repeat silent over %gs is a new occurrence",
        decider,
        settings.rearm_s,
    )
    log.info(
        "listening for traps on %s:%d/udp (%s)",
        settings.trap_host,
        settings.trap_port,
        snmpconf.describe(snmp),
    )

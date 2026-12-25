"""Starting the spooled intake: the engine's queue, its feed, and the ingest process (ADR #450).

Split from `engine/operate/intake.py` at the module guard (ADR #540): the feed is what reads the
spool; this is only how the three pieces are wired together at start-up, on a socket bound in the
main process so that a port in use still fails start-up as it always did.
"""

from __future__ import annotations

import asyncio
import logging

from netcorenoc.crosscutting.process.settings import Settings
from netcorenoc.engine.operate.intake import QUEUE_SIZE, SpoolFeed
from netcorenoc.ingest.pipeline import process
from netcorenoc.ingest.wire import snmpconf
from netcorenoc.ingest.wire.receiver import QueueItem
from netcorenoc.store import Store

__all__ = ["start_spooled"]

log = logging.getLogger("netcorenoc")


async def start_spooled(
    store: Store,
    settings: Settings,
    allowlist: str,
    community_key: bytes | None,
    policy: snmpconf.SnmpPolicy,
) -> tuple[asyncio.Queue[QueueItem], SpoolFeed, process.IngestProcess]:
    """The engine's queue, the feed that fills it from the spool, and the ingest process that
    writes the spool — on a socket bound here, so a port in use fails start-up as it always did."""
    queue: asyncio.Queue[QueueItem] = asyncio.Queue(maxsize=QUEUE_SIZE)
    directory = settings.spool_path
    feed = await SpoolFeed.open(directory, queue, store)
    sock = await process.bind(settings.trap_host, settings.trap_port)
    ingest = process.IngestProcess(
        sock,
        allowlist,
        community_key,
        policy,
        directory,
        int(settings.spool_max_mb * 2**20),
        on_written=feed.written,
    )
    feed.disk = lambda: ingest.spool
    feed.decode = ingest.decoder.decode
    try:
        await ingest.start()
    except BaseException:
        sock.close()
        raise
    log.info(
        "traps are spooled in %s; classification resumes after record %d", directory, feed.cursor
    )
    return queue, feed, ingest

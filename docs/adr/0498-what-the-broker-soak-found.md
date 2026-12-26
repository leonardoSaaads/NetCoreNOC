# 498. What the broker soak found

Release: v0.31.0

- **Context**: five networks run together for hours on one appliance — a large ISP core of 3 000
  routers with storms of 600 at once on its own port, two regions of one ISP sharing one private
  plan, a small ISP behind a remote proxy, a corporate range on the standard port, unclaimed
  sources — with the appliance stopped for two minutes mid-run while the proxy kept receiving.
- **Decision**: a broker's own read returns its counts (`store.broker`): without them its page said
  0 elements and offered *Remove* on a broker that had received traps (the server refused it).
- **Decision**: the Overview and the busiest-assets panel drop an answer for a broker no longer
  chosen: an *All brokers* read still in flight overwrote the chosen broker's chart.
- **Decision**: the sidebar's *Situations* count is every broker's while a broker's screens are
  open (the stream then follows that broker).
- **Reason**: found in a browser against the soak's appliance; each is the kind of disagreement
  between two numbers on one screen that makes an operator stop trusting both.
- **Decision** (F158): a stop is bounded by the process itself. The first `SIGTERM`/`SIGINT` arms a
  60 s watchdog (`faulthandler.dump_traceback_later`, a C thread that fires even when the event
  loop or a lock is what is stuck) and starts the graceful stop; past the limit every thread's stack
  goes to stderr and the process exits 1, releasing the schema's lock. A second signal does both at
  once. The compose file gives the container 75 s (`stop_grace_period`): Docker's default 10 s cut
  the drain and the final maintenance pass, which take about 15 s under a storm.
- **Decision** (F158): a cancelled `executemany` on the writer runs to its end before the writer is
  used again (`store/db.py`); the caller's cancellation still stands. Requests still in flight at a stop are
  cancelled by uvicorn after 3 s (`HTTP_STOP_S`), inside the 5 s the stop gives the server, so its
  shutdown finishes; a proxy's cancelled batch is sent again.
- **Reason**: in the soak, a `SIGTERM` after an hour of storms closed the HTTP port within seconds
  but the process never exited; it held the schema's lock for 55 minutes and the restart was
  refused. Reproduced, the writer was mid-`executemany` (the varbind profiles' flush) and waiting
  on the client: asyncpg cancelled mid-pipeline stops sending, and every later statement waited.
  The runner's steps are each bounded (§A.5) only if the writer answers; the watchdog keeps the
  promise for whatever else may not, and its dump names it.

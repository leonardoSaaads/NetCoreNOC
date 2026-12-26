# 563. A stop loses no trap, and a lone replica stops at once

Release: v0.31.0

- **Context**: on k3s, a pod deleted while 120 traps a second arrived lost 41 of 3,000, and the web
  took 23 s to come back. The worker was cancelled in the middle of a trap it
  had taken off the queue; that trap was neither classified nor on disk. It is the likely cause of the
  two traps the zone drill of #543 lost; that drill was not run again.
- **Decision**:
  - **What is in hand is finished.** A cancelled worker leaves the traps it holds in `in_hand`; the
    stop classifies them first, then the queue, within `STOP_GRACE_S`. A write already sent to the
    database is awaited to its end (`crosscutting/process/finish.py`), never abandoned halfway.
  - **A replica alone does not linger.** The 20 s a receiver stays open after its web closes is for
    the load balancer to move the traffic to another replica. With `replicas: 1` there is none, so
    it only delayed the next pod: it stops at once.
  - **A backlog handed over is drained batch after batch.** Another pod's spool was read at one
    batch per tick, 250 traps a second; now a full batch is followed by the next at once.
  - **The proxy tries again within 10 s**, not 30, and paces what it kept, 0.1 s between batches: a
    backlog no longer earns itself HTTP 429 from the appliance it has just found again. A server that
    says nothing for 10 s is asked again too: a pod that dies with a batch in hand held it for 30.
  - **A proxy's batch in flight is answered.** The process that spools it stops first, and nobody
    answered for it: the web server waited 3 s, cancelled the request, and the proxy was told HTTP
    500. What was sent before the stop is acknowledged as that process ends, and what comes after is
    refused at once (503: the proxy keeps it).
- **Consequences**: measured on k3s, 1,600 traps at 200/s through a proxy, the pod deleted halfway:
  after a graceful delete and a forced one every trap is classified, once, with no 429; the web is
  back in 11.0 s and 7.6 s. `kill -9` still depends on the spool, as #452 says.
- Tests: `tests/ingest/test_stop.py`, `tests/ingest/test_ingest_process.py`,
  `tests/ops/test_takeover.py`, `tests/ingest/test_proxy_forwarder.py`.

# 450. Every accepted trap is spooled raw to disk before it is decoded or classified

Release: v0.31.0

- **Decision**: the ingest process does four things per datagram — read it, stamp its arrival,
  check the allowlist, append it **raw** to an append-only spool (`ingest/spool.py`: segments named
  by their first sequence number, CRC-32 per record, one `fdatasync` per group of up to 1 024) —
  and a decoder process (`ingest/decoder.py`, the same `TrapReceiver`) turns records into events
  when the engine's intake (`engine/operate/intake.py`) asks. The intake puts events on the
  engine's queue with `await queue.put` — backpressure, never a drop — and each batch writes the
  spool's **cursor** into `meta` in its own transaction, so the database and the cursor are one
  fact. A segment wholly behind the cursor is deleted only after a passive WAL checkpoint has made
  that cursor durable (`synchronous=NORMAL` can undo a commit on a power cut).
- **Failure modes, each with an outcome**: a storage error rolls the batch back and retries it with
  backoff (was: the batch was dropped, F11); an engine crash rewinds the intake to the cursor and
  replays what was in flight one record at a time, setting aside in `dead-letter.jsonl` the one the
  engine still cannot classify; a datagram that stops the decoder is quarantined by its metadata
  after a restart; a spool at `NETCORENOC_SPOOL_MAX_MB` or a refusing disk keeps traps in the
  receiver's memory, then counts them as dropped, warns, and makes `/readyz` not ready. A torn
  tail is cut at the writer's start, a corrupt record skipped (CRC), a second writer refused (lock).
- **Rollback rebuilds memory from the database**: the store's id caches are cleared and the
  engine's membership re-read, because a rolled-back batch had applied both as it went. Replays
  through a storage error and through an engine crash group exactly as an uninterrupted run
  (`tests/ingest/test_intake.py`).
- **Readiness is not the KPI**: `/readyz` no longer fails for a full queue or a late trap. Taking a
  UDP receiver out of rotation for being behind loses traps in front of it.
- **Industry precedent**: Zabbix's SNMP trapper reads a file `snmptrapd` appends to and keeps its
  offset in the database; Kafka keeps segments and a committed consumer offset.
- **Reason, measured** (`make storm`, 4 vCPU): with a receiver that decoded before spooling, 4 238 of
  a 20 000-trap storm at 5 000/s were dropped by the kernel into an 8 MiB buffer; spooling raw,
  none, and all 20 000 were classified. Before the spool a full queue, a restart or a crash lost
  whatever was in memory.

# 545. The retention sweep, a batch at a time, each under a statement timeout

Release: v0.31.0

- **Context**: the retention sweep was one transaction inside the maintenance pass — a `DELETE`
  per table over everything past the bound, under the store's lock. After a long stop, an import
  or a shorter retention, that was millions of rows at once: the ingest path waited behind the
  lock, and because those statements could legitimately run for minutes, the writer could carry
  no statement timeout, which is why ADR #540 needed a guard for a frozen primary.
- **Decision**:
  1. **Batches** (`engine/operate/pruning.py`, `store/retention.py`): at most 1 000 rows a
     statement (`PRUNE_BATCH`), each batch its own transaction under the lock for that batch only,
     inside `SET LOCAL statement_timeout` of 5 s. A batch that times out is rolled back and the next
     one is half the size. The steps keep their order — situations, then the alarms they freed,
     the early clears, the quarantine — and a cursor remembers where a pass stopped.
  2. **A budget**: the sweep runs once a minute and stops after 5 s; the next pass goes on from
     the cursor, so a backlog drains over minutes without the lock ever held for more than a batch.
  3. The training dataset's sink is pruned 5 000 rows a statement a pass (`DATASET_BATCH`).
  4. `Store.prune` (the CLI, the tests) walks the same batches in one transaction.
  5. **The frozen-primary guard stays**: a statement timeout runs on the server, and a frozen
     server never fires it. A writer-wide `statement_timeout` is now possible — no statement of
     the appliance is meant to run long — but is not set: a timeout on the batch path is enough,
     and one on every statement would need every other path measured first.
- **Rejected**: partitioning the alarm tables by time (a `DROP` instead of a `DELETE`, but the
  situations link alarms across partitions, and a schema change for a sweep that batches solve).
- **Consequences**: `engine/operate/pruning.py` (new), `maintenance.py`, `engine.py`;
  `store/retention.py`, `dataset.py`. Tests: `tests/store/test_pruning.py` (any batch size
  collects what one sweep did; a pass out of budget stops and the next goes on; a batch past its
  timeout is walked again smaller; the timeout is the server's), `tests/dataset/test_dataset.py`.

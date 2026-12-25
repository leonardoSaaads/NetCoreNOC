"""Which spool a cursor belongs to (ADR #542).

The cursor — the number of the last spool record classified, committed with the batch that
classified it (ADR #450) — was one ``meta`` row, ``spool.cursor``. It names a position in **one**
spool, and the spool is a directory on the appliance's own disk, so two things could make it name
the wrong one:

* **A data volume recreated empty.** The new spool numbers its records from 1 again, under a cursor
  of thousands, and every trap it took was read as classified already: skipped, silently.
* **A second appliance taking over** (Kubernetes, ADR #542). Each pod has its own spool; the one
  that takes over read the other's cursor, with the same result.

So each spool directory carries an identity, written once beside its segments (``spool.id``), and
its cursor is the row ``spool.cursor.<identity>``. A spool with no row of its own starts at 0 —
every record it holds is read — unless it is the spool an earlier release kept the one-row cursor
for: that cursor is adopted, once, and the old row removed so no other spool can adopt it too.
"""

from __future__ import annotations

import asyncio
import os
import re
import uuid
from pathlib import Path

from netcorenoc.ingest.pipeline import spool as spool_files
from netcorenoc.store import Store

__all__ = ["ID_FILE", "LEGACY_KEY", "cursor_key", "identity", "resume"]

ID_FILE = "spool.id"
#: The one-row cursor of releases before ADR #542.
LEGACY_KEY = "spool.cursor"
_ID = re.compile(r"^[0-9a-f]{32}$")


def cursor_key(spool: str) -> str:
    """The ``meta`` row this spool's cursor is committed in."""
    return f"spool.cursor.{spool}"


def identity(directory: Path) -> str:
    """This spool's identity: read, or made and made durable on first use."""
    path = directory / ID_FILE
    try:
        found = path.read_text(encoding="ascii").strip()
    except FileNotFoundError, UnicodeDecodeError:
        found = ""
    if _ID.match(found):
        return found
    made = uuid.uuid4().hex
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(ID_FILE + ".tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, made.encode("ascii") + b"\n")
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(temporary, path)
    directory_fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)
    return made


def _holds(directory: Path, cursor: int) -> bool:
    """Whether ``cursor`` is a position in this spool: at or after its first record, at or before
    its last. Segments wholly behind the cursor are deleted (ADR #450), so the first one left starts
    at most one past it; a cursor beyond the last record belongs to a spool that is gone."""
    found = spool_files.segments(directory)
    if not found or found[0][0] > cursor + 1:
        return False
    first, newest = found[-1]
    records, _end, _corrupt = spool_files.parse(newest.read_bytes(), 0)
    last = records[-1][0] if records else first - 1
    return cursor <= last


async def resume(store: Store, directory: Path) -> tuple[str, int]:
    """This spool's identity and the cursor to resume after (0: from its first record)."""
    spool = await asyncio.to_thread(identity, directory)
    key = cursor_key(spool)
    async with store.lock:
        stored = await store.get_meta(key)
        if stored is None:
            legacy = await store.get_meta(LEGACY_KEY)
            if legacy is not None and await asyncio.to_thread(_holds, directory, int(legacy)):
                await store.set_meta(key, legacy)
                await store.del_meta(LEGACY_KEY)
                await store.commit()
                stored = legacy
    return spool, int(stored) if stored else 0

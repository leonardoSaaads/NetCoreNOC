"""`netcorenoc availability`: record a backup or a drill; check a key file kept apart (ADR #540).

The backup service (`deploy/backup/`), a systemd timer or a person rehearsing a restore on a fresh
host records what ran with ``availability record``; the appliance compares the newest good one
against its thresholds and warns when one is overdue. ``availability check-key`` answers the
question a restore depends on and nobody asks until it is too late: *does the copy of the key file
we kept apart still open this database?* It reads the file's key **identifier** — derived from the
key, saying nothing about it — and compares it with the one this database recorded; the key itself
is never printed, logged or stored. Each check is recorded too, as a ``key_check``.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import time
from datetime import datetime
from pathlib import Path

from netcorenoc.crosscutting.process.settings import Settings
from netcorenoc.crosscutting.sealing import secretbox, vault
from netcorenoc.store.cli.database import store_for
from netcorenoc.store.core.sealing import KID_META

__all__ = ["check_key", "parse_instant", "record", "run_record"]

#: Who a record from this command line says recorded it: not a person the appliance knows.
RECORDED_BY = "cli"


def parse_instant(text: str) -> float:
    """Epoch seconds, or an ISO 8601 time with its offset (``2026-12-10T03:00:00+00:00``)."""
    try:
        return float(text)
    except ValueError:
        moment = datetime.fromisoformat(text)
        if moment.tzinfo is None:
            raise ValueError(f"{text!r} has no time zone; add +00:00 or Z") from None
        return moment.timestamp()


async def record(
    settings: Settings,
    *,
    kind: str,
    tool: str,
    started_at: float,
    finished_at: float,
    ok: bool,
    size: int | None,
    detail: str,
) -> int:
    """Write one record; its id."""
    store = store_for(settings, readers=1, exclusive=False)  # beside the running appliance
    await store.open()
    try:
        async with store.lock:
            run_id = await store.record_backup_run(
                kind=kind,
                tool=tool,
                started_at=started_at,
                finished_at=finished_at,
                ok=ok,
                size=size,
                detail=detail[:2000],
                recorded_by=RECORDED_BY,
                recorded_at=time.time(),
            )
            await store.commit()
        return run_id
    finally:
        await store.close()


def _key_ids(path: Path, which: str) -> list[str]:
    """The identifiers of the keys in ``path``, the one in use first — never a key — or a reason
    it holds none. A file in the middle of a rotation holds two (ADR #544)."""
    try:
        keys = vault.parse_keys(path.read_text(encoding="ascii"), str(path))
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError(f"{path}: not a readable base64 key file ({type(exc).__name__})") from exc
    except vault.VaultError as exc:
        raise ValueError(f"not a readable base64 key file: {exc}") from exc
    if which == "secret":
        return [kid.hex() for kid in vault.Vault.from_keys(keys).kids]
    return [kid.hex() for kid in secretbox.SecretBox.from_keys(keys).kids]


async def _recorded_id(settings: Settings, which: str, size: int) -> str | None:
    store = store_for(settings, readers=1, exclusive=False)  # beside the running appliance
    await store.open()
    try:
        async with store.lock:
            if which == "secret":
                return await store.get_meta(KID_META)
            cur = await store.conn.execute("SELECT sealed FROM noc_secret LIMIT 1")
            row = await cur.fetchone()
        if row is None:
            return None
        blob = base64.urlsafe_b64decode(str(row[0]).removeprefix(secretbox.PREFIX))
        return blob[:size].hex()  # a sealed credential begins with its key's identifier
    finally:
        await store.close()


async def check_key(settings: Settings, path: Path, which: str) -> tuple[bool, str]:
    """Whether the key file at ``path`` is this database's ``which`` key (``secret``: personal
    data and passwords; ``secrets``: the NOC vault); and the sentence that says so. Recorded."""
    started = time.time()
    try:
        held = _key_ids(path, which)
    except ValueError as exc:
        ok, message = False, str(exc)
    else:
        expected = await _recorded_id(settings, which, len(bytes.fromhex(held[0])))
        if expected is None:
            ok = False
            message = (
                "no device credential is sealed yet, so there is nothing to check this key "
                "against: check it again once the NOC holds one"
                if which == "secrets"
                else "this database has recorded no secret key yet: start the appliance once"
            )
        else:
            ok = expected in held
            found = ", ".join(held)
            message = (
                f"{path} holds this database's {which} key (key {expected})"
                if ok
                else f"{path} is NOT this database's {which} key (key {found}; it needs {expected})"
            )
    await record(
        settings,
        kind="key_check",
        tool=f"{which}.key",
        started_at=started,
        finished_at=time.time(),
        ok=ok,
        size=None,
        detail=message,
    )
    return ok, message


def run_record(settings: Settings, args: argparse.Namespace) -> int:
    """The ``availability record`` command; the record's id."""
    finished = parse_instant(args.finished) if args.finished else time.time()
    started = parse_instant(args.started) if args.started else finished - float(args.took)
    return asyncio.run(
        record(
            settings,
            kind=args.kind.replace("-", "_"),
            tool=args.tool,
            started_at=started,
            finished_at=finished,
            ok=not args.failed,
            size=args.bytes,
            detail=args.detail,
        )
    )

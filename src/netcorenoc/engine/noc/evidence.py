"""What a check found, put in the case: its words, its readings, its files (ADRs #594, #595, #602).

One place for a routine's step, an agent's use of a plugin and a person's, so that a case says the
same thing whoever asked: a line of its history, with the numbers read and the files
brought under it. The caller holds the store's lock or its transaction, and commits.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from netcorenoc.engine.noc import case_ops
from netcorenoc.engine.noc.case_ops import Actor
from netcorenoc.engine.noc.casefiles import MAX_IN_CASE, MAX_TOTAL, CaseFile, size_of
from netcorenoc.engine.noc.readings import Reading

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["put", "room"]


async def room(store: Store, sid: int, files: Sequence[CaseFile]) -> str:
    """Why the case cannot keep ``files`` as well as those it has; empty when it can."""
    count, size = await store.noc_case_file_usage(sid)
    if count + len(files) > MAX_IN_CASE:
        return f"This case has its {MAX_IN_CASE} files already"
    if size + sum(len(found.data) for found in files) > MAX_TOTAL:
        return f"This case has {size_of(size)} of files, and keeps at most {size_of(MAX_TOTAL)}"
    return ""


async def put(
    store: Store,
    sid: int,
    text: str,
    now: float,
    actor: Actor,
    *,
    files: Sequence[CaseFile] = (),
    readings: Sequence[Reading] = (),
) -> list[int]:
    """Say ``text`` on the case's feed, with ``files`` and ``readings`` under it, and answer the
    files' numbers. Past what a case keeps (:func:`room`) the line says that what came was not."""
    full = await room(store, sid, files) if files else ""
    if full:
        text, files = f"{text}\n{full}: not kept.", ()
    post = await case_ops.event(store, sid, text, now, actor)
    kept = [await store.noc_add_case_file(sid, post, found, now) for found in files]
    await store.noc_add_readings(sid, post, readings, now)
    return kept

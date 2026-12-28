"""What a check found, put in the case: its words, its readings, its files (ADRs #594, #595).

One place for a routine's step, an agent's use of a plugin and a person's, so that a case says the
same thing whoever asked: a line of its history, with the numbers read and the trace or picture
brought under it. The caller holds the store's lock or its transaction, and commits.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from netcorenoc.engine.noc import case_ops
from netcorenoc.engine.noc.case_ops import Actor
from netcorenoc.engine.noc.casefiles import MAX_IN_CASE, CaseFile
from netcorenoc.engine.noc.readings import Reading

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["put"]


async def put(
    store: Store,
    sid: int,
    text: str,
    now: float,
    actor: Actor,
    *,
    files: Sequence[CaseFile] = (),
    readings: Sequence[Reading] = (),
) -> None:
    """Say ``text`` on the case's feed, with ``files`` and ``readings`` under it. A case keeps
    :data:`MAX_IN_CASE` files; past them the line says that what came was not kept."""
    room = MAX_IN_CASE - await store.noc_case_file_count(sid) if files else 0
    if len(files) > room:
        text = f"{text}\nThis case has its {MAX_IN_CASE} files already: not kept."
    post = await case_ops.event(store, sid, text, now, actor)
    for found in files[: max(room, 0)]:
        await store.noc_add_case_file(sid, post, found, now)
    await store.noc_add_readings(sid, post, readings, now)

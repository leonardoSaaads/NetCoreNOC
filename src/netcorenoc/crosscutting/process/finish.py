"""Work a cancellation does not cut in half (F158, ADR #563).

A task cancelled while it waits for the database leaves the statement in an unknown state: half a
pipelined batch sent, or a COMMIT the server may or may not have taken. :func:`to_the_end` lets the
work finish and raises the cancellation after it, so what follows a stop knows where it stands.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable
from typing import Any

__all__ = ["to_the_end"]


async def to_the_end[T](work: Awaitable[T], within_s: float | None = None) -> T:
    """The result of ``work``. A cancellation that arrives meanwhile is raised once it is done.

    ``within_s`` bounds that wait: work still running after it is cancelled too, and given as long
    again to undo what it started — a database that no longer answers must not hold a stop for ever.
    ``None`` waits for as long as it takes.
    """
    task = asyncio.ensure_future(work)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await _settled(task, within_s)
        if not task.done():
            task.cancel()
            await _settled(task, within_s)
        if task.done() and not task.cancelled():
            task.exception()  # retrieved: what failed is reported by the next one to use it
        raise


async def _settled(task: asyncio.Future[Any], within_s: float | None) -> None:
    """Wait for ``task`` to end, at most ``within_s``, through any further cancellation."""
    loop = asyncio.get_running_loop()
    until = None if within_s is None else loop.time() + within_s
    while not task.done():
        left = None if until is None else until - loop.time()
        if left is not None and left <= 0:
            return
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.wait([task], timeout=left)

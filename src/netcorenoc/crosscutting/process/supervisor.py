"""Keeping the appliance's long-lived background tasks alive (§A.5, F10).

Moved out of `runner.py` in v0.29.0, at the 400-line module guard, when the host sampler learned to
record the trap rate and the batch latency (ADR #437). `runner` re-exports it by identity, so
`netcorenoc.runner.Supervisor` and `netcorenoc.main.Supervisor` are this class.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

__all__ = ["SUPERVISOR_BACKOFF_BASE_S", "SUPERVISOR_BACKOFF_MAX_S", "Supervisor"]

log = logging.getLogger("netcorenoc")

SUPERVISOR_BACKOFF_BASE_S = 1.0
SUPERVISOR_BACKOFF_MAX_S = 30.0
#: ADR #540: the longest wait after a *transient* failure (the database unreachable). A failover
#: ends within the leader's lease; waiting longer than this after that only adds to the outage.
SUPERVISOR_TRANSIENT_MAX_S = 4.0
#: A task that ran this long before it failed starts its backoff again from the base.
SUPERVISOR_HEALTHY_S = 60.0


@dataclass
class Supervisor:
    """Keeps long-lived background tasks alive (§A.5, F10).

    A supervised task that raises is logged (through the redaction filter), counted, and — where
    a restart is safe — restarted with capped exponential backoff; the crash is surfaced through
    ``operator_warnings()`` so it is never silent. A *cancelled* task (graceful shutdown) is never
    restarted. This supervises the engine and the maintenance loop only; the trap datagram path
    lives in the receiver's UDP callback, which cannot raise into the event loop, and is untouched.

    **A transient failure is not a defect** (ADR #540). An exception of a ``transient`` type — the
    runner passes the store's storage errors: no database host writable, mid-failover — is logged
    in one line (the first of a run of them, then every 12th), without a traceback, and restarted
    within ``transient_max`` seconds: measured in the lab, the doubling wait (1, 2, 4, 8, 16 s ...)
    left the engine idle half a minute after the new primary was writable. ``cause`` tells the
    spool which kind stopped the engine, so a trap in flight is never set aside for the database's
    fault. And a task that ran ``healthy_s`` before it failed starts its backoff again, so a crash
    a week ago does not slow today's restart.
    """

    crashes: dict[str, int] = field(default_factory=dict)
    last_error: dict[str, str] = field(default_factory=dict)
    last_transient: dict[str, bool] = field(default_factory=dict)
    backoff_base: float = SUPERVISOR_BACKOFF_BASE_S
    backoff_max: float = SUPERVISOR_BACKOFF_MAX_S
    transient: tuple[type[BaseException], ...] = ()
    transient_max: float = SUPERVISOR_TRANSIENT_MAX_S
    healthy_s: float = SUPERVISOR_HEALTHY_S

    async def run(self, name: str, factory: Callable[[], Any], *, restart: bool = True) -> None:
        delay, streak = self.backoff_base, 0  # streak: transient stops in a row
        while True:
            started = time.monotonic()
            try:
                await factory()
                return  # a task that returns cleanly is done (infinite loops never do)
            except asyncio.CancelledError:
                raise  # shutdown — propagate, never restart
            except Exception as exc:  # the supervisor's whole job is to catch and recover
                transient = isinstance(exc, self.transient)
                self.crashes[name] = self.crashes.get(name, 0) + 1
                self.last_error[name] = type(exc).__name__
                self.last_transient[name] = transient
                healthy = time.monotonic() - started >= self.healthy_s
                streak = streak + 1 if transient and not healthy else int(transient)
                if transient and (streak == 1 or streak % 12 == 0):  # the first, every 12th
                    log.warning(
                        "supervised task %r stopped: the database is unreachable (%s: %s); "
                        "restarting",
                        name,
                        type(exc).__name__,
                        exc,
                    )
                elif not transient:
                    log.exception("supervised task %r crashed (restart=%s)", name, restart)
                if not restart:
                    return
                if healthy:
                    delay = self.backoff_base
                await asyncio.sleep(min(delay, self.transient_max) if transient else delay)
                delay = min(delay * 2, self.backoff_max)

    def cause(self, name: str) -> tuple[str, bool]:
        """What last stopped ``name``: the exception's name, and whether it was transient."""
        return self.last_error.get(name, ""), self.last_transient.get(name, False)

    def warnings(self) -> list[str]:
        return [
            f"Background task '{name}' crashed {n} time(s) (last: {self.last_error.get(name, '?')})"
            " and was restarted; ingestion/correlation may have paused. Check the logs."
            for name, n in sorted(self.crashes.items())
            if n > 0
        ]

"""The appliance's event loop: it keeps the database's address when the DNS stops answering (#577).

A cluster's DNS can go with the node that went. The standby then holds the lock, asks where the
database is, and hears nothing: on k3s, with its one CoreDNS on the frozen node, **nothing led for
as long as the node was away**. The address had not changed; only who tells it was gone. So the
last good answer is kept and used when no new one comes: what RFC 8767 does for a resolver.

* **Only for the names given**, the database URL's. Every other lookup is asyncio's own.
* **A fresh answer always wins.** The kept one serves when the DNS fails or takes over `WAIT_S`. A
  DNS that answers "no such name" is believed.
* **Asked again every `REFRESH_S`.** A standby may connect once and then wait for months, while a
  provider moves its load balancer.
* **On the loop, and not in the URL.** The driver still connects to the *name*, so ``verify-full``
  checks the certificate against it.

Each lookup has a thread of its own: with the DNS away one takes up to a minute (every search domain
in turn), and in asyncio's shared pool they would keep files and other work waiting, and a stop too.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import socket
import threading
from collections.abc import Collection
from typing import Any

__all__ = ["REFRESH_S", "WAIT_S", "Loop"]

log = logging.getLogger("netcorenoc")

#: How long a new answer is waited for when there is a kept one (RFC 8767's client response timer).
WAIT_S = 1.8
REFRESH_S = 300.0

_OPTIONS = ("family", "type", "proto", "flags")  # as `socket.getaddrinfo` takes them, in order
Question = tuple[Any, Any, int, int, int, int]


class Loop(asyncio.SelectorEventLoop):
    """asyncio's loop on Unix, with a memory for the names in ``keep``."""

    def __init__(self, keep: Collection[str] = ()) -> None:
        super().__init__()
        self._keep = frozenset(keep)
        self._known: dict[Question, list[Any]] = {}
        self._asked: dict[Question, asyncio.Future[list[Any]]] = {}
        self._again: dict[Question, asyncio.TimerHandle] = {}
        self._away: set[str] = set()  # the names served from memory now: said once

    async def getaddrinfo(self, host: Any, port: Any, **options: int) -> list[Any]:
        if host not in self._keep:
            return await super().getaddrinfo(host, port, **options)
        family, kind, proto, flags = (options.get(o, 0) for o in _OPTIONS)
        question = (host, port, family, kind, proto, flags)
        answer = self._ask(question)
        known = self._known.get(question)
        if known is None:
            return await asyncio.shield(answer)
        await asyncio.wait({answer}, timeout=WAIT_S)
        if answer.done():
            error = answer.exception()
            if error is None:
                return answer.result()
            if isinstance(error, socket.gaierror) and error.errno == socket.EAI_NONAME:
                raise error
        if host not in self._away:
            self._away.add(host)
            log.warning("the DNS does not answer for %s: using the address it last gave", host)
        return known

    def _ask(self, question: Question) -> asyncio.Future[list[Any]]:
        """The answer under way to ``question``, asked now when none is."""
        if (answer := self._asked.get(question)) is None:
            answer = self._asked[question] = self.create_future()
            look_up = threading.Thread(target=self._look_up, args=(question,), daemon=True)
            look_up.start()
        return answer

    def _look_up(self, question: Question) -> None:
        found: list[Any] | OSError
        try:
            found = socket.getaddrinfo(*question)
        except OSError as exc:
            found = exc
        with contextlib.suppress(RuntimeError):  # the loop closed meanwhile
            self.call_soon_threadsafe(self._learn, question, found)

    def _learn(self, question: Question, found: list[Any] | OSError) -> None:
        answer = self._asked.pop(question)
        if isinstance(found, OSError):
            answer.set_exception(found)
            answer.exception()  # a refresh has nobody waiting for it
        else:
            answer.set_result(found)
            self._known[question] = found
            if question[0] in self._away:
                self._away.discard(question[0])
                log.info("the DNS answers for %s again", question[0])
        if (timer := self._again.get(question)) is not None:
            timer.cancel()
        self._again[question] = self.call_later(REFRESH_S, self._ask, question)

"""Whose rows a statement may touch (ADR #610): the customers a request was given, and no others.

The application decides what each person sees, route by route. This is the wall behind it: a route
that forgets to ask is answered by a database that shows it nothing of anybody else. The policies
are in migration 0071; here is what tells the server, before each statement, for whom it is.

* **The appliance's own work** — its loops, the engine, a routine that was started — is for every
  customer, as it must be: :data:`EVERY`.
* **A request** begins as nobody's (`nobody`), and is given its customers by the one place that
  decides them (`Perimeter.scope_for`, `limit`). Until then it reads no customer's rows.

It is said per statement and not per connection: the writer is one connection, shared by the engine
and by every request that writes, so what holds for one statement says nothing of the next. A
`ContextVar` follows the task, and a task started from a request inherits its limits; one that goes
on by itself is started under `appliance`.
"""

from __future__ import annotations

import contextlib
from collections.abc import Collection, Iterator
from contextvars import ContextVar

__all__ = ["EVERY", "SETTING", "appliance", "asked", "limit", "nobody"]

#: What the policies read on the server: customers' ids, or :data:`EVERY`. Absent, none is seen.
SETTING = "netcorenoc.customers"
EVERY = "*"
NOBODY = ""

_rows: ContextVar[str] = ContextVar("netcorenoc_rows", default=EVERY)


def asked() -> str:
    """For whom the statement about to be sent is, as the server is told."""
    return _rows.get()


def limit(customers: Collection[int] | None) -> None:
    """From here on this task touches these customers' rows alone; None: every customer's."""
    said = EVERY if customers is None else ",".join(str(int(c)) for c in sorted(customers))
    _rows.set(said)


@contextlib.contextmanager
def _within(value: str) -> Iterator[None]:
    token = _rows.set(value)
    try:
        yield
    finally:
        _rows.reset(token)


def nobody() -> contextlib.AbstractContextManager[None]:
    """A request, until it is known who asks and what they may see."""
    return _within(NOBODY)


def appliance() -> contextlib.AbstractContextManager[None]:
    """Work the appliance does on its own account, although a limited request led to it: what must
    be written whoever asked. The caller has decided that it may."""
    return _within(EVERY)

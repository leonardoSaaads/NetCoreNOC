"""What the store's errors mean: which a retry outlives, which a setting fixes (ADR #452).

Out of `db.py` at the 400-line guard when following a failover added to it (ADR #540); `db.py` and
the package re-export every name, so ``from netcorenoc.store import STORAGE_ERRORS`` is unchanged.
"""

from __future__ import annotations

import asyncpg

__all__ = ["OPEN_ERRORS", "STORAGE_ERRORS", "OutOfRangeError"]


class OutOfRangeError(ValueError):
    """A parameter no column can hold — an id past 2**31 - 1, say (ADR #493).

    The driver refuses it while encoding, before anything reaches the server, so the transaction is
    untouched. Such a value names no row, and the API answers it as a request it cannot serve, not
    as the server error it used to be (`GET /api/noc/customers/99999999999` was a 500)."""


#: Errors a retry can outlive: the connection dropped, the server is restarting or failing over,
#: the disk or the connection slots are full, a deadlock or a serialisation conflict. Anything else
#: — a constraint violation, a syntax error — is a defect and is raised, never retried.
#: ``InternalClientError`` (ADR #542): asyncpg 0.32 raises it — *"cannot switch to state 12; another
#: operation (2) is in progress"* — for a statement sent on a connection the server has just ended
#: while it was idle (``pg_terminate_backend``, a switchover's shutdown); about one ending in eight
#: in the lab, the others raising ``ConnectionDoesNotExistError`` or ``InterfaceError``. The
#: connection is closed after it every time. Not counted here, it was a crash: the engine's
#: supervisor backed off as for a defect and the spool set aside the trap in flight.
STORAGE_ERRORS: tuple[type[BaseException], ...] = (
    asyncpg.PostgresConnectionError,
    asyncpg.InterfaceError,
    asyncpg.exceptions.InternalClientError,
    asyncpg.exceptions.InsufficientResourcesError,
    asyncpg.exceptions.OperatorInterventionError,
    asyncpg.exceptions.TransactionRollbackError,
    asyncpg.exceptions.ReadOnlySQLTransactionError,
    ConnectionError,
    OSError,
    TimeoutError,
)

#: What opening a store can raise that an operator fixes by correcting the settings: everything a
#: retry can outlive, plus a role, a password, a database or a schema the server does not know.
OPEN_ERRORS: tuple[type[BaseException], ...] = (*STORAGE_ERRORS, asyncpg.PostgresError)

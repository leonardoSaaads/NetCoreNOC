"""The correlator's entry point: ``python -m netcorenoc.main``.

**This stays a module, not a package** (DECISIONS #89). `README.md`, the `Makefile`, the
`Dockerfile`, `docker-compose.yml` and `MIGRATION.md` all print `python -m netcorenoc.main`, and
turning this into a package would need `main/__main__.py` and change the semantics of the one
command every operator types — a behaviour change wearing a structural hat.

Everything below the entry point is a **re-export**. `netcorenoc.main` has been the import path
since v0.1.0 and stays it: `from netcorenoc.main import Engine, Settings, run` keeps working
verbatim, so the v0.7.3 split is invisible from outside. Where the code actually lives:

* `engine.py` — the `Engine`, the batch lock, and the whole ingest path
* `runner.py` — `run()`, the `Supervisor`, and the process wiring
* `settings.py` — `Settings` and the environment
* `maintenance.py`, `gaps.py`, `scorer_lifecycle.py` — the periodic work off the ingest path
"""

from __future__ import annotations

import asyncio
import contextlib
import faulthandler
import logging
import os
import signal
import sys
import threading
import traceback
import warnings
from collections.abc import Callable

from netcorenoc import __version__
from netcorenoc.crosscutting.process import names
from netcorenoc.crosscutting.process.logsetup import configure_logging
from netcorenoc.crosscutting.process.settings import (
    ENV_PREFIX,
    Settings,
    SettingsError,
    read_env,
)
from netcorenoc.engine.operate.engine import IDLE_CLOSE_S, Engine
from netcorenoc.engine.operate.flap import FlapDetector
from netcorenoc.engine.operate.gaps import GAP_CLOSE_S, GapTracker
from netcorenoc.engine.operate.takeover import StepDownError
from netcorenoc.runner import HttpServerStartError, Supervisor, operator_warnings, run
from netcorenoc.store.core import failover

# The re-export surface, written down rather than inherited by accident: `mypy --strict` forbids
# implicit re-export, which makes this list the explicit statement of what `netcorenoc.main` is.
# Everything here appeared in the v0.7.3 Gate 0 import inventory and must keep resolving.
__all__ = [
    "ENV_PREFIX",
    "GAP_CLOSE_S",
    "IDLE_CLOSE_S",
    "Engine",
    "FlapDetector",
    "GapTracker",
    "HttpServerStartError",
    "Settings",
    "SettingsError",
    "Supervisor",
    "main",
    "operator_warnings",
    "read_env",
    "run",
]


#: The startup refusals an operator is expected to read and act on, as opposed to the ones that
#: mean this code is wrong. Each carries a sentence naming the setting and what to do about it, so
#: printing the sentence and exiting 2 is more useful than twenty frames of traceback above it
#: (F69). Anything not listed here still gets its full traceback, deliberately: an unexpected
#: exception is a defect and the frames are the report.
_OPERATOR_ERRORS = (SettingsError, HttpServerStartError, StepDownError)


#: What `--help` prints. The server takes no arguments: every setting is an environment variable,
#: so this names the few an operator sets first and where the rest are.
USAGE = """usage: python -m netcorenoc.main [--help | --version]

Runs the NetCoreNOC appliance: the SNMP trap receiver, the correlator and the web console.
It takes no arguments; it is configured by environment variables. The ones set most often:

  NETCORENOC_DATABASE_URL  the PostgreSQL database   (default postgresql://netcorenoc@localhost
                           /netcorenoc); its password may come from
                           NETCORENOC_DATABASE_PASSWORD_FILE (a Docker secret)
  NETCORENOC_TRAP_PORT   UDP port traps arrive on          (default 162)
  NETCORENOC_HTTP_PORT   TCP port of the console and API   (default 8080)
  NETCORENOC_ALLOWLIST   CIDRs allowed to send traps       (default: any)
  NETCORENOC_TLS_CERT / NETCORENOC_TLS_KEY   serve HTTPS   (default: plain HTTP)

On first start the log prints a one-time admin password. Every setting: docs/configure.md.
Tools that read the database (audit, account recovery): python -m netcorenoc --help"""


def main(argv: list[str] | None = None) -> None:
    """The server's entry point. **Arguments are refused, not ignored** (v0.28.0): `--help` used
    to start the appliance, which on a host where it already runs fails on a bound port and, where
    it does not, quietly starts a second one."""
    args = sys.argv[1:] if argv is None else argv
    if args:
        if args[0] in ("-h", "--help"):
            print(USAGE)  # noqa: T201
            raise SystemExit(0)
        if args[0] == "--version":
            print(f"netcorenoc {__version__}")  # noqa: T201
            raise SystemExit(0)
        print(  # noqa: T201
            f"netcorenoc.main takes no arguments (got {' '.join(args)!r}); it is configured by "
            "environment variables. See --help.",
            file=sys.stderr,
        )
        raise SystemExit(2)
    code = 0
    try:
        _main()
    except _OPERATOR_ERRORS as exc:
        logging.getLogger("netcorenoc").error("%s", exc)
        code = 2
    except Exception:
        traceback.print_exc()
        code = 1
    _leave(code)


def _leave(code: int) -> None:
    """End, and at once if a thread still waits for somebody's answer: a model may take ten minutes
    to give it, and Python would wait for the thread. By now what had to be kept is kept and the
    schema's lock is free, so nobody needs that answer."""
    main_thread = threading.main_thread()
    if any(t is not main_thread and not t.daemon for t in threading.enumerate()):
        logging.getLogger("netcorenoc").info("stopped, without waiting for an answer not yet given")
        logging.shutdown()
        os._exit(code)
    if code:
        raise SystemExit(code)


#: ADR #498: how long a stop may take. Each of the runner's steps is bounded (§A.5) and the whole
#: stop takes about 15 s under a storm; past this the process writes every thread's stack to stderr
#: and exits, so a stop that hangs can never hold the schema's lock (the soak's held it an hour).
STOP_LIMIT_S = 60.0
#: How long the threads of a finished stop are given to end by themselves.
THREADS_LIMIT_S = 1.0


def _stopper(task: asyncio.Task[None]) -> Callable[[], None]:
    """The first SIGINT or SIGTERM starts the graceful stop under a watchdog; a second one ends
    the process at once. Either way, a stop that did not finish leaves its stacks in the log."""
    asked = False

    def stop() -> None:
        nonlocal asked
        if asked:
            faulthandler.dump_traceback(all_threads=True)
            os._exit(1)
        asked = True
        logging.getLogger("netcorenoc").info("stopping (at most %.0f s)", STOP_LIMIT_S)
        # A C thread, so it fires even when the event loop or a lock is what is stuck.
        faulthandler.dump_traceback_later(STOP_LIMIT_S, exit=True)
        task.cancel()

    return stop


def _main() -> None:
    settings = Settings.from_env()
    configure_logging(settings.log_json)
    loop_main = names.Loop(failover.hosts(settings.database_url))  # ADR #577
    task = loop_main.create_task(run(settings))
    stop = _stopper(task)
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop_main.add_signal_handler(sig, stop)
    try:
        with contextlib.suppress(asyncio.CancelledError):
            loop_main.run_until_complete(task)
    finally:
        # The idle threads end here; one that waits for an answer is left to `_leave`.
        with warnings.catch_warnings(action="ignore", category=RuntimeWarning):
            loop_main.run_until_complete(loop_main.shutdown_default_executor(THREADS_LIMIT_S))


if __name__ == "__main__":
    main()

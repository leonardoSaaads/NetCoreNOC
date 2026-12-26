"""Emergency access, watched (ADR #574): could the super admin get in today, and did they?

Asked only while everyone else signs in through the identity provider. A way in nobody has tried is
a way in nobody has, so what would stop it — no authenticator, a password never chosen — is said
before the day it is needed; and a use is a warning for a day, on the bell every admin reads.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from netcorenoc.engine.operate.availdb import age, check
from netcorenoc.store import Store

__all__ = ["KEY", "check_access", "read"]

KEY = "emergency"
LABEL = "Emergency access"
TOLD_FOR_S = 86_400.0


async def read(store: Store) -> dict[str, Any] | None:
    """What :func:`check_access` judges; None when passwords are not for emergencies here. The
    caller holds a reader."""
    if not (await store.sso_config()).emergency_only:
        return None
    return await store.emergency_access()


def check_access(found: dict[str, Any] | None, now: float) -> list[dict[str, Any]]:
    """One check, or none when there is nothing to watch."""
    if found is None:
        return []
    used, name = found["used_at"], found["username"]
    if used is not None and now - used < TOLD_FOR_S:
        when = datetime.fromtimestamp(used, UTC).strftime("%Y-%m-%d %H:%M UTC")
        detail = (
            f"The super admin's emergency password was used at {when}. If nobody expected it, "
            "change it and read Audit."
        )
        return [check(KEY, "warn", LABEL, detail)]
    if name is None or not found["ready"]:
        detail = (
            "Nobody could get in if the identity provider stopped answering: the super admin has "
            "no authenticator, or never chose a password. Sign in as them once."
        )
        return [check(KEY, "warn", LABEL, detail)]
    last = f"last used {age(now - used)} ago" if used is not None else "never used"
    return [check(KEY, "ok", LABEL, f"{name} can sign in with a password and a code; {last}.")]

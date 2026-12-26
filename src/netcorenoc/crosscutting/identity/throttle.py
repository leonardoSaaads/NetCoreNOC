"""Exponential lockout after repeated failures, per username and per source address.

In memory: one process answers sign-ins (DECISIONS v0.2 #15), and a restart that forgets a lockout
costs an attacker more than it gives them. The same class guards the second step's code and the
step-up's.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["LOCKOUT_MAX_S", "LOCKOUT_THRESHOLD", "THROTTLE_KEYS", "LoginThrottle"]

# Login throttle: after this many consecutive failures, exponential lockout to a cap.
LOCKOUT_THRESHOLD = 5
LOCKOUT_BASE_S = 1.0
LOCKOUT_MAX_S = 15 * 60.0

#: How many usernames / addresses the throttle remembers before it starts forgetting the least
#: dangerous ones. Memory is bounded; **a lockout is never what gets forgotten first** (v0.28.0).
THROTTLE_KEYS = 4096


@dataclass
class _Attempts:
    fails: int = 0
    locked_until: float = 0.0


class LoginThrottle:
    """Per-username and per-source-IP exponential lockout after repeated failures."""

    def __init__(self) -> None:
        self._by_user: dict[str, _Attempts] = {}
        self._by_ip: dict[str, _Attempts] = {}

    @staticmethod
    def _delay(fails: int) -> float:
        if fails < LOCKOUT_THRESHOLD:
            return 0.0
        return float(min(LOCKOUT_BASE_S * (2 ** (fails - LOCKOUT_THRESHOLD)), LOCKOUT_MAX_S))

    def locked_for(self, username: str, source_ip: str, now: float) -> float:
        """Seconds of lockout remaining (0 if the caller may attempt a login)."""
        remaining = 0.0
        for state in (self._by_user.get(username), self._by_ip.get(source_ip)):
            if state is not None:
                remaining = max(remaining, state.locked_until - now)
        return max(0.0, remaining)

    def record_failure(self, username: str, source_ip: str, now: float) -> None:
        for table, key in ((self._by_user, username), (self._by_ip, source_ip)):
            state = table.setdefault(key, _Attempts())
            state.fails += 1
            delay = self._delay(state.fails)
            if delay > 0.0:
                state.locked_until = now + delay
        self._bound(now)

    def record_success(self, username: str, source_ip: str) -> None:
        self._by_user.pop(username, None)
        self._by_ip.pop(source_ip, None)

    def _bound(self, now: float) -> None:
        """Bound memory against username/address churn **without resetting a lockout**.

        Until v0.28.0 this cleared the whole table past 4 096 keys. Failed logins under 4 097
        throwaway usernames — trivially sourced from rotating IPv6 addresses, each under its own
        per-address limit — therefore wiped the backoff on `admin` too, and the guessing resumed
        at full speed. Now the entries that impose nothing go first (below the threshold, or
        with their lock long expired), and only then the locks that end soonest; the 15-minute
        lock on an attacked account outlives a flood of fresh one-second ones.
        """
        for table in (self._by_user, self._by_ip):
            if len(table) <= THROTTLE_KEYS:
                continue
            stale = now - LOCKOUT_MAX_S
            for key in [
                k
                for k, st in table.items()
                if st.fails < LOCKOUT_THRESHOLD or st.locked_until < stale
            ]:
                del table[key]
            if len(table) > THROTTLE_KEYS:
                keep = sorted(table.items(), key=lambda kv: kv[1].locked_until)[-THROTTLE_KEYS:]
                table.clear()
                table.update(keep)

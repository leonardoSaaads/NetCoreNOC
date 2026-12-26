# 434. The perimeter bounds what an unauthenticated client can make it hold

Release: v0.28.0

- **Context**: the login throttle and the HTTP rate limiter both `clear()`ed their whole table past
  4 096 keys, so throwaway usernames or addresses (rotating IPv6) reset the backoff on the account
  under attack. And every JSON route read its whole body before validating it, including
  `POST /api/login`: a few multi-hundred-MiB posts reached the 512 MiB container limit.
- **Decision**: the throttle forgets entries below the lockout threshold or long expired first, then
  the soonest-ending locks; the limiter forgets the fullest buckets first (`tests/test_auth.py`).
  `api/body_limit.py` refuses any body over 1 MiB with 413 before a route reads it, inside the
  perimeter so the answer carries its headers (`tests/test_body_limit.py`).

# 240. The password policy is served, not restated in JavaScript

Release: v0.15.3

- **Decision**: `auth.password_policy()` returns `{min, max, rule}` from the same constants
  `validate_password` reads, and it travels on `/api/me` **and** on the login route's
  `must_change_password` response. The console renders nothing at all until the server has said.
  No new route.
- **Reason**: V.2 asks for an indicator that reflects the policy the server actually enforces, and
  a `12` written into `password.js` would be a second source of truth about what a valid password
  is — the day `MIN_PASSWORD` moved, the sign-in card would confidently show the old bound. It goes
  on the login response as well because the forced first change happens **before a session exists**,
  so `/api/me` is not reachable at the one moment the console needs the numbers. Adding a route for
  it was rejected: the client already makes this round trip, and VII.5 asks for a reason the
  alternative was worse rather than a third endpoint.
- **Measured**: `rule` is `"length"`, and that is the honest part — this project follows NIST
  SP 800-63B and has **no composition requirement at all**. A meter asking for a digit and a symbol
  would invent a rule the appliance does not enforce, which is the same defect as showing the wrong
  minimum with the sign reversed. The served surface is unchanged at 44 `/api` pairs; two response
  bodies changed shape and the behaviour record is where that is pinned.

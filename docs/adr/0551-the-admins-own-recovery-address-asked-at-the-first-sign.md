# 551. The admin's own recovery address, asked at the first sign-in

Release: v0.31.0

- **Context**: the owner: an admin whose own address differs from the one Settings → Email sends
  from has, after losing the password, no way back — the bootstrap admin has no recovery address,
  and nothing asked for one.
- **Decision**: the forced first change asks for the person's own recovery address when the account
  has none: **required of an admin**, offered (optional) to anyone else (`api/access/auth.py`,
  `recovery_email` in the `must_change_password` answer, said only after the password is
  verified). A change without it, or with something that is not an address, is refused and the
  password change rolled back with it. The address is sealed like any other (ADR #453); the audit
  row says it was set, never what it is. Whoever may manage people (`users.manage`, the resolved
  capability, not the role's rank) and has none sees it in the bell, with a link to Your account.
- **Consequences**: the sign-in card carries a fourth field the first time. The last resort is
  unchanged: `netcorenoc admin reset-password` on the host. Tests: `tests/security/test_auth.py`.

# 482. Two-factor sign-in for every person: an authenticator code after the password

Release: v0.31.0

- **Context**: the password was every account's only factor; ADR #456 left a placeholder for the
  second in the vault's step-up. The owner asked for two-factor sign-in, **mandatory**, set up at
  the first sign-in with a QR code, recovery codes to keep, and the first code to prove it works.
- **Decision** (`crosscutting/totp.py`): codes are TOTP (RFC 6238 — HMAC-SHA1, six digits, 30
  seconds, one step either side accepted), standard library only, so Google Authenticator, Authy,
  1Password and Microsoft Authenticator all read the same `otpauth://` link. A code is accepted
  **once**: the step it was accepted for is recorded and a code for that step or an earlier one is
  refused (`REPLAY_GUARD`, on in production and asserted). Ten **recovery codes** per enrolment,
  single-use, stored as keyed digests (HMAC under the appliance's key), never in clear.
- **Decision** (`crosscutting/qrcode.py`): the QR code is drawn **by the appliance** — byte mode,
  level M, versions 1–20, masks scored by the standard's penalty — and sent as rows of modules the
  console draws as one inline SVG path. No new dependency, no third-party script near the secret,
  and the page's CSP (`img-src 'self'`) is untouched. Its output is identical, bit for bit, to
  Project Nayuki's reference encoder over 768 sizes and masks; the test pins one digest.
- **Decision** (`migrations/0045_two_factor.sql`, `crosscutting/twostep.py`,
  `api/routes/two_factor.py`): `POST /api/login` checks the password and opens **no session**: it
  answers with a challenge (256 random bits; only its SHA-256 is stored; ten minutes; five wrong
  codes). `POST /api/login/code` answers it — the authenticator's code, or a recovery code — and
  only then is the session opened and its cookie set. A person without an authenticator (everyone
  the first time, anyone an admin reset) is shown a new secret, its QR code and ten recovery codes
  in the challenge; the secret becomes theirs only when the first code from the app is right, so an
  abandoned enrolment enrols nothing. Wrong codes count against **a throttle of their own** that a
  right password does not reset. Every session open at the migration ends (they were opened by a
  password alone). Service tokens are untouched.
- **Decision**: the vault's step-up (ADR #456) checks the code for real: `stepup.second_factor`
  answers `verified`, `failed` or `not-enrolled`, records the step, and a refusal says so.
- **Decision**: a person manages their own authenticator under *Your account → Security*: when it
  was set up and last used, recovery codes left, **new recovery codes** and **move to a new phone**
  (each asks for the password and a current code). An admin can **reset someone else's**
  (`POST /api/users/{uid}/two-factor/reset`, never their own); the CLI's
  `python -m netcorenoc admin reset-two-factor <user>` is the break-glass for the only admin.
  Audited as `twofactor.enroll`, `twofactor.recovery_codes`, `twofactor.reset`, and `login.ok`
  records how the second factor was given.
- **Decision** (`ui/app/login.js`, `ui/app/twofactor.js`): on screen, the password card moves left
  and locks; the second step slides in beside it — the QR code, the key as text on request, the
  recovery codes (copy, save as text) with "I saved them" required before the code — hidden by
  default, as dots after "Show codes", in clear only after "I'm ready — show them", so a screen in
  a public place gives nothing away (the key as text likewise) — and the code as
  six boxes over one real input (one-time-code autofill). An enrolled person sees only the six
  boxes and "Lost your phone? Use a recovery code". Below 900 px the card steps aside.
- **Reason**: a password is one stolen string away from an account; a code from a phone is not.

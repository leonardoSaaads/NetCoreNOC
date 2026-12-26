# 574. The super admin keeps a password, for emergencies

Release: v0.32.0

- **Decision**: with single sign-on, passwords are for everyone who has one, or for the **super admin
  alone**. The super admin is never an account of the provider's: a trigger in the database refuses it,
  whatever writes. The second choice cannot be made until the super admin could get in today: a
  password they chose, and an authenticator.
- **Reason**: the provider fails on the day the network does, which is the day this console is needed. A
  way in that depends on it is no way in; one that is used quietly is an attacker's.
- **Never quiet**: its own audit action (`login.emergency`), a warning in the bell for a day, and an
  email to every admin. The bell also says when the super admin could *not* get in.
- **A password that is right and not allowed is told so**, after it was checked; a wrong one hears what it
  always heard, so the mode reveals nothing about an account.

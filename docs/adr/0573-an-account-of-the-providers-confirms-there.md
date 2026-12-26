# 573. An account of the provider's confirms at the provider

Release: v0.32.0

- **Context**: what matters most — revealing a credential, switching agents on, deleting a person — asks
  who is there again (#456, #482). An account of the provider's has no password or authenticator here.
- **Decision**: it signs in at the provider again, in a window of its own (`prompt=login`,
  `max_age=0`), and the act carries the handle of that one sign-in: the same person, the same session,
  spent by its use, worth nothing after two minutes. The provider must say *when* it asked
  (`auth_time`); one that lets the person through on a session it remembers has proved nothing.
- **Reason**: trusting the open session would remove the step-up from everyone in a company, which is
  who it is for. A window keeps the half-filled form behind it.
- **The window**: opened in the click, or the browser blocks it; its `opener` is cut before it leaves;
  it ends on `/sso-done.html`, which closes it. The page asks the server for the outcome and never
  reads the window, whose state a provider's page can hide.

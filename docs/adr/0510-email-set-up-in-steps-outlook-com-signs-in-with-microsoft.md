# 510. Email set up in steps; Outlook.com signs in with Microsoft

Release: v0.31.0

- **Context**: the owner could not send from a personal Outlook account: the console said the
  password was wrong and to use an app password. Microsoft no longer accepts a password — an app
  password neither — for SMTP or IMAP on Outlook.com and Hotmail: it answers `535 5.7.139 basic
  authentication is disabled`, and `smtp-mail.outlook.com` and `smtp.office365.com` answer alike.
  Gmail, Yahoo and iCloud still take an app password. The owner also asked for the email setup in
  steps, as Maintenance is — provider, account, test, save, each step validated — and for a
  customer's email to keep its own login on its Email tab rather than in Access.
- **Decision (Microsoft's sign-in)**: OAuth 2.0 with Microsoft's **device code** flow
  (`crosscutting/mailauth.py`): the console shows a code and `microsoft.com/devicelogin`, the
  mailbox's owner approves on any device, and the appliance polls — no redirect has to reach it,
  so it works behind NAT. It needs the application (client) ID of the owner's own Microsoft Entra
  registration (personal accounts allowed, public client flows on, `SMTP.Send` and
  `IMAP.AccessAsUser.All`). Sending presents a fresh access token as `XOAUTH2` (SMTP and IMAP);
  a refresh token Microsoft rotates is stored. The sign-in belongs to whoever started it
  (`api/signin_flows.py`); the device code and the tokens stay in the server and reach storage
  only when the settings are saved — sealed, never returned, logged or audited.
- **Decision (the providers)**: *Outlook.com / Hotmail / Live* (`smtp-mail.outlook.com`, Microsoft's
  sign-in only) is its own choice beside *Microsoft 365* (sign-in, or a password while the tenant
  allows it); each provider carries the steps to its app password. A refused sign-in says what it
  means — 5.7.139 names Microsoft's sign-in — instead of calling the password wrong.
- **Decision (test before save)**: `POST /api/email/test` takes the draft the wizard is about to
  save, and a customer's `POST …/mail/try` sends a test and signs in to its inbox, storing
  nothing. `POST …/mail/account` keeps a customer's mailbox: its login sealed in the **vault** as the
  customer's SMTP (and IMAP) credential — the same box, custodians only, every act audited — and
  its email settings pointed at them. Access lists host credentials only.

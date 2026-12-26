# 445. Recovery by email, through an SMTP server an admin configures

Release: v0.30.0

- **Decision**: Settings → Email configures SMTP with provider presets (Gmail, Microsoft 365,
  Yahoo, iCloud, Zoho, SendGrid, Amazon SES, Mailgun) and every Zabbix-like field for a custom
  server; `smtplib` only, run in a thread. A person's recovery address is `user.email` (migration
  0029), set by themselves or an admin. `POST /api/password-reset` answers one sentence whatever it
  is given and sends from a background task (no oracle, no timing); the link carries 256 random
  bits stored as SHA-256, lives 30 minutes, works once, is superseded by the next, and points at the
  configured console address — never the request's Host header (reset poisoning). Requests are
  bounded per address and per account; a reset revokes every session.
- **The SMTP password is stored in the database** because the appliance must present it; it is
  never returned, logged or audited, and `NETCORENOC_SMTP_PASSWORD` keeps it out of the file.

# 549. Replies read by UID, read or not — and from Settings → Email's own inbox

Release: v0.31.0

- **Context**: the owner's report (2026-12-18): a customer update left through the appliance's
  Gmail (Settings → Email), the owner answered it from Outlook, and the answer never reached the
  case — *"é muito importante, pois assim os agentes de IA poderiam continuar trabalhando com o
  que eu respondi"*. Two causes in the code. **(a)** Settings → Email only sent: replies were read
  from a customer's own mailbox (ADR #481) and nowhere else, so a reply to an update the appliance's
  server carried went to an inbox nothing read. **(b)** A mailbox was read by `UID SEARCH UNSEEN`
  and each message marked `\Seen`: a reply a person opened before the next pass — a minute at
  most, and the owner's screenshot shows it opened in Gmail — was never read. Both reproduced
  against a real IMAP server (GreenMail 2.1.5): the old search returned the other message only.
  The owner's Gmail could not be read from the build sandbox — its proxy carries HTTPS on 443
  alone, not IMAPS on 993 — so the mechanism was proven on GreenMail, not on that mailbox.
- **Decision**: a mailbox is read the way RFC 9051 §2.3.1.1 and RFC 4549 §4.3 have a client
  synchronise: **by the UIDs after the last one examined**, while INBOX's `UIDVALIDITY` is the one
  recorded with that position (`crosscutting/inbox.py`, `fetch_new`, `Cursor`). INBOX is opened
  read-only (`EXAMINE`) and no flag is ever set: the people who read the mailbox see what they
  always saw. A position kept for another mailbox (a digest of server, port and account — never
  the address) or another UIDVALIDITY starts again from the last seven days; the Message-ID
  recorded with every message taken keeps one from being posted twice, and a copy of the NOC's own
  update in the inbox (the NOC copied itself) is known, not a reply. The position moves in the
  transaction that records the messages, so a pass that fails half-way reads them again. A
  customer's position is three columns of `noc_customer_mail` (migration 0061).
  **Settings → Email may name the same account's IMAP server** (`crosscutting/mailread.py`; the
  wizard's Replies box, Gmail's `imap.gmail.com` filled in): the same login — app password or
  Microsoft sign-in — reads its INBOX. That mailbox serves every customer and is often a person's
  own, so only the headers of a new message are read first and only one that names a case — the
  tag in its subject, or a reference to a message the appliance wrote, whose Message-IDs now carry
  the mark `.netcorenoc@` — is fetched whole; it is taken only from an address a customer of that
  case registered (`mail_loop._route`), and everything else is passed over and recorded nowhere.
  Settings → Email says whether replies are read, when, and what went wrong; a customer without a
  mailbox of its own says where its replies go. Outlook's rule of underscores above its `From:`
  block, and Gmail's attribution folded over two lines, now end the reply's text too.
- **Consequences**: replies reach the case whether or not anyone opened them first, through either
  mailbox; the appliance needs read access only. A mailbox reconnected after a week away misses
  what is older than seven days. Python 3.13+ verifies certificates strictly (`VERIFY_X509_STRICT`):
  a private IMAP server's certificate needs its key identifiers. Tests:
  `tests/api/customers/test_mail_replies.py` (an in-memory IMAP server, `tests/support/fakeimap.py`),
  `test_noc_customer_mail.py`; the lab's `labmail.py` serves UID ranges and headers.

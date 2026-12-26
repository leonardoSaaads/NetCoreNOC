# 481. Each customer's equipment access and its email; secure Telnet; AI providers under Agents

Release: v0.31.0

- **Context**: the owner's model of a NOC with many customers, each with its own circuits,
  equipment, documents and instructions: an agent working a case should identify the customer,
  read its book and reach its devices with **that customer's** credentials — not search one
  vault-wide list and cross-reference the customer's documents for an address. And the customer
  should hear about its case by email, and its reply should come back to the case.
- **Decision** (`migrations/0044_customer_access_mail.sql`, `api/routes/secrets.py`): a device
  credential carries the **customer** it belongs to (`noc_secret.organization_id`). It is stored
  from the customer's book (*Customers → a customer → Access*), listed by customer
  (`GET /api/noc/secrets?customer_id=`), and moved by a custodian with a step-up. It is not part of
  the seal's binding: moving it changes who reads it in a list, not which machine it opens. A
  credential stored before belongs to none and is listed under *Vault access → Not assigned* until
  someone assigns it. An agent's list (`noc_list_credentials`) names each credential's customer.
- **Decision** (`engine/noc/kinds.py`, `engine/noc/telnet.py`, `api/routes/noc_exec.py`): **secure
  Telnet** — a `telnet` credential, Telnet over TLS first (port 992), plain Telnet for equipment
  with nothing else (the form warns that it sends the password in the clear). The executor runs one
  read-only command (`commands.check`) over it: options refused but echo and suppress-go-ahead, the
  login and password prompts answered, a pager's *More* answered with a space. Over TLS the
  certificate is **pinned on first use**, as an SSH host key is (ADR #462), and a different one is
  refused before the username is sent.
- **Decision** (`engine/noc/custmail.py`, `engine/noc/mail_loop.py`, `crosscutting/inbox.py`,
  `api/routes/customer_mail.py`): each customer has an **Email** part: the recipients and copies of
  its customer update, a sender, and two credentials of its own in the vault (`smtp`, `imap`, a
  `mail` group no agent leases). Sending the customer update also emails it — through the
  customer's SMTP credential, opened inside the appliance, or the appliance's own server (Settings
  → Email) — with the case's tag in the subject (`[NetCoreNOC #123] …`) and a Message-ID kept in
  `noc_case_mail`. Every minute the customer's IMAP inbox is read (TLS only, unread messages, at most
  20 a pass, 256 KiB each, marked read once fetched). A reply is matched to its case by the message
  it references, or by the tag; it is **posted to the case's feed as the customer's**
  (`author_kind = 'customer'`, visible to everyone who reads the case), its quoted history cut and
  its text bounded; a case pending goes back to the queue (`customer_email`) **unassigned**, so the
  routing gives it to the agent at its tier with the fewest cases — the balance the owner asked
  for. A reply from an address the customer did not register (recipients, copies, workbook), an
  automatic reply and a message read twice are never posted; one naming another customer's case is
  kept as `unmatched`. Changing which credential sends and reads is a custodian's act; the rest is
  the book, kept by who works cases. Audited as `noc.customer.mail`.
- **Decision** (`ui/app/views/agents.js`, `ui/app/views/secrets.js`): the AI providers' keys move to
  **Agents → AI providers**, beside the agents that run on them; what was *Secrets* is **Vault
  access**: the custodians, the NOC's leads and the agent tokens, and the credentials no customer
  owns yet. `#/secrets/{id}` still opens any credential.
- **Reason**: an agent that starts from the case's customer finds its credentials, circuits and
  instructions in one place; a customer that answers by email is heard by the case it answered;
  and a reply that brings a case back is work for whichever agent is free, not for the one that
  happened to have it.

# 507. The Default customer: every broker points to exactly one NOC customer

Release: v0.31.0

- **Context**: a broker has always belonged to one organization (`broker.organization_id`), and the
  Default broker to the default organization — but that organization was no customer of the NOC:
  its cases had no book to open, it was not listed under Customers, and its broker's edit screen
  offered "Default organization". The owner asked for a **Default** customer from the first boot,
  renamed at will, so that every broker — ten of them may share two customers — points to one.
- **Decision**: the default organization **is** the Default customer. Migration `0050` renames
  "Default organization" to "Default" where nobody renamed it; the NOC lists it first, opens its
  book from a case, emails it, and refuses to end it (409, "rename it instead"). A customer is
  renamed in place (`POST /api/organizations/{id}/name`, admin, audited; its handle stays).
- **Decision**: a fresh appliance writes one example of each part of the Default customer's book —
  instructions, a work contact, an additional document and a circuit — by `system:example`, in the
  first boot's transaction and only when that book is wholly empty; an upgraded appliance is never
  touched (`engine/noc/samples.py`).
- **Decision (the customer's page)**: the workbook is the **Work Contact**; the page names the
  brokers that point to the customer; **Access**, **Email** and **Routines** — what the NOC
  operates by — are three cards above the other tabs, each saying what it holds. Access is for the
  customer's **hosts** only (SSH, SNMP, Telnet, SFTP, an API) and opens on a banner that says so:
  sealed in the vault, leased to agents as a token, never shown to them. A circuit can be
  **cloned**: a new one with every field and hop, its name marked as a copy.
- **Decision (a broker's page)**: the edit form has three groups — the broker, its NOC customer
  (with what that means), how its traps arrive — each field with its label above and one line
  below; the read view names the customer, linked.

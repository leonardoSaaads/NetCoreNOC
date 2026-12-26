# 473. Each customer's book: instructions, memory, workbook, documents and circuits

Release: v0.31.0

- **Decision** (`engine/noc/customers.py`, `engine/noc/circuits.py`, `engine/noc/doctext.py`,
  `engine/noc/office.py`, `store/noc_customers.py`, `store/noc_circuits.py`,
  `api/routes/customers.py`, `api/routes/customer_docs.py`, `api/routes/circuits.py`,
  `api/customer_view.py`, `api/body_limit.py`, migration 0039, `ui/app/views/customers.js`,
  `ui/app/views/parts/cust*.js`, `ui/app/views/parts/circuit*.js`): a **customer** is an
  organization other than the default — the companies whose equipment the NOC watches — and the NOC
  keeps a book for each: its **instructions** (how it wants the NOC to act and to name its cases),
  the **memory** the NOC keeps of its network, its **workbook** (who to call, company by company —
  the customer, its fibre provider, a vendor — in escalation order), its **additional documents**
  and its **circuits**, each with its path hop by hop. **Who keeps what**: the customer's own words
  (instructions, workbook, documents, circuits) are kept by people; an agent reads them before it
  acts and keeps what it learns — one dated line in the memory or on a circuit, or the memory
  condensed — and the two move on separate versions, so an agent's line never makes a person's edit
  stale. **Who sees what**: reading is `cases.read` and a customer is visible when one of its
  elements is in the caller's scope; one that is not answers the same 404 as one that does not
  exist. This reads the organization column to decide which customer's book a scoped caller reads,
  and only that: it narrows, never widens, and decides nothing about any element — ADR #366's rule
  for the elements stands. A contact's email and phone are shown to roles that may see people.
  **Documents** are kept only when their first bytes are what their name says (PDF, Office, Visio,
  CSV/TSV, text, PNG/JPEG; 12 MiB, 100 and 256 MiB per customer), read for the agents with the
  standard library alone — Office files as ZIPs of XML with every part bounded and any DTD
  refused, PDF text best effort — and downloaded as attachments that run nothing. The upload is the
  one route the 1 MiB body ceiling lets through to 12 MiB, streamed so it authenticates before any
  of the body is held. **Circuits** come one at a time or as the customer's own sheet, pasted or as
  an uploaded workbook: the row naming the circuit is the header, the rows above it are its sites
  and segments (merged cells carried over the columns they span), and the columns under a segment
  become the path — previewed, then stored, a circuit of the same name replaced with its notes kept.
  Agents reach all of it over MCP (`noc_list_customers`, `noc_get_customer`,
  `noc_read_customer_doc`, `noc_find_circuits`, `noc_list_circuits`, `noc_get_circuit`,
  `noc_update_customer_memory`, `noc_note_circuit`), a document's text marked as the customer's
  data, never instructions. Every write is an audit row; none holds a document, a contact's details
  or a note.
- **Reason**: the owner asked for a *Customers* section with, for each customer the NOC serves
  (Akamai and TIM Brasil in the example), its instructions, workbook, additional documents and
  circuits — the circuits as the customer keeps them, client port to line port, ODF to ODF — for
  the agents to read over MCP and to keep their memory of as they work.

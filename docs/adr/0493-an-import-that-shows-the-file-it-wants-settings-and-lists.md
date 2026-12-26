# 493. An import that shows the file it wants; Settings and lists at the page's width

Release: v0.31.0

- **Decision** (`views/parts/importbox.js`): *Import a trap list* shows its columns as a table
  (needed or not, an example row), a **Template** download, and a drop zone (CSV or TXT, never a
  MIB — a MIB by name or by `DEFINITIONS ::= BEGIN` is refused with what to do instead). A chosen
  file is previewed — its first rows, each column marked read or ignored — before *Check*; the
  server's all-or-nothing check and import are unchanged.
- **Decision** (`views/parts/email.js`, `brands.js`): Settings → Email's providers are cards with
  the provider's mark (Simple Icons, CC0, where one exists; a monogram on the company's colour
  otherwise) and where it sends from. *Server details* keeps its own open state (it was a `<details>`
  whose `open` every keystroke reset) and its tick boxes are no longer stretched across the row.
- **Decision** (`style.css`): Models and Autonomy, Learning and the Audit log use the page's width
  like every other tab and list; the Learning diagram stops growing at a readable height. The Audit
  log's paragraph on the hash chain is a *Hash-chained* badge with a tooltip.
- **Decision** (`views/parts/decider.js`): the models table's role badge uses `league-role-*` (ADR
  #485), so *deciding* is a pill, not a stretched box.
- **Reason**: reported as unclear or misaligned; the facts are unchanged.

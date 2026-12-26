# 459. A situation the broker opens is a case the NOC works, in the same transaction

Release: v0.31.0

- **Decision** (`migrations/0034_noc_cases.sql`, `engine/noc/cases.py`, `engine/noc/case_ops.py`,
  `engine/noc/case_loop.py`, `api/routes/cases.py`): a trigger on `situation` gives every situation
  that becomes `open` a `noc_case` row in the transaction that opened it, so every path to `open`
  — promotion, feedback, a move, a merge, a split, a hand clear, autonomy, an operator's split —
  is covered and the broker's code is unchanged. A trap still belongs to one situation; a case is
  that situation, worked, keyed by its id. The case starts `new`; a supervised loop (every 5 s,
  off the ingest path) dispatches it to automated checks or to the **NOC queue**, takes a pending
  case back to the queue when its next update comes, resolves an untaken case whose situation
  resolved on its own (or merged), asks an owner to **validate** one that did, and closes a case
  resolved a day ago. Statuses are the handbook's super-states: queue, working, ten pending
  statuses (customer, carrier/fiber provider, scheduled maintenance, dispatch, device access,
  connectivity, vendor, site access, field tech, RCA), validate, resolved, closed. Leaving
  `working` for a pending status requires the complete **customer update** — title, description,
  executive summary, current analysis, NOC next step, customer next step, and a next update in the
  future. Taking is `cases.work` (editor); every other act is the owner's (`cases.manage`, admin,
  acts on any). Resolving needs a cause from a closed vocabulary and the solution; it closes the
  situation, and clears its alarms only when the resolver states they were verified clear on the
  device — then as the broker's own `manual_clear` gestures (`api/case_close.py`). Each act is one
  write transaction, one `noc.case.*` audit row, and an internal event in the feed. Retention keeps
  a situation that has a case. Each organization whose elements the situation touches may have its
  own executive summary; the case's is the default. Case routes are `scoped`, through the same
  predicate as the situation's.
- **Reason**: the owner asked for a Salesforce-like case on every situation that reaches `open`,
  with the five fields, an executive summary per company, a queue, pending statuses that wait for
  a next update, and the handbook's lifecycle. One trigger rather than a call on each path, because
  a path added later must not be able to forget the NOC.

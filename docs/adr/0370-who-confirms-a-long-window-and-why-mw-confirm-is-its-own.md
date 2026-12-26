# 370. Who confirms a long window, and why `mw.confirm` is its own capability

Release: v0.21.0

- **D6**: up to six hours, no confirmation. Over six hours, an editor or admin confirms and the
  window waits in `pending_confirmation` — **collecting nothing** — until they do. An unconfirmed
  window that expires suppresses not one trap, which is II.7's second edge answered in the only
  direction that is safe: the failure mode of "waiting" is noise, the failure mode of "assume
  confirmed" is silence.
- **II.7's first edge — who.** A window created by an **agent** waits for a human editor or admin,
  and the agent may not confirm its own; `Principal.is_token` is the one place that is decided, and
  it reads `kind` rather than guessing from an actor's name. A window created by a **human** editor
  or admin may be confirmed by that same person: the form asks for an explicit second gesture, not
  a second person.
- **Four-eyes is not invented here.** This appliance has no four-eyes policy anywhere else, and
  adding one in the single place nobody asked for it is how a product acquires rules its operators
  cannot predict. Instead `mw.confirm` is a **separate capability** from `mw.write`, exactly as
  #256 separated its pair: `resolve_capabilities` is `ceiling ∩ policy`, so a deployment that wants
  four eyes withholds `mw.confirm` from the role holding `mw.write`. One capability would make that
  arrangement unreachable.

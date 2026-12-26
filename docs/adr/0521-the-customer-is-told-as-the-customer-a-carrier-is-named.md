# 521. The customer is told as the customer; a carrier is named as the carrier

Release: v0.31.0

- **Context**: in the CaboHOC lab the case's first messages were the agent's ticket to Zayo.
  The customer update's draft addressed "whoever the case's last message went to", and the agent's
  answer to the customer's complaint reached Zayo. Zayo's own reply then reached the feed as
  "Email from the customer", and the case went back to the queue because "the customer answered".
- **Decision (recipients)**: the customer update goes to the recipients the customer set for its
  updates; else to those of the case's last message without a carrier or a vendor of the
  customer's workbook; else to the customer's own people in it — never to a carrier
  (`custmail.update_recipients`). The agents' rules say a carrier's ticket is its own thread.
- **Decision (labels)**: an email from an address the workbook gives a carrier or a vendor reads
  "Email from Zayo, the carrier", its author "Zayo <repairs@zayo.example>"; the queue's reason is
  "An email answered it". The feed also shows a person's display name, not the username they sign
  in with, an agent's twice-escaped line breaks are restored, and the case's climb names whom it
  reaches ("Escalates to Atlas (Tier 3)") — the old label said one tier above the case.
- **Decision (nobody left waiting)**: a case whose situation clears while an agent holds it moves
  to "Validate resolution" and **wakes that agent** to confirm on the devices; an email, or a
  person's post, that arrives while it waits for validation wakes it too. And a wake-up about
  another case is a run of its own: wake-ups still coalesce, but only for the same case (or for
  none) — merged into a run about case 2, the lab's customer's mention on case 1 was lost.
- **Decision (the neighbouring case)**: an agent woken about a case is told of the other cases on
  the same devices, live or changed in the last day — the lab's customer reported alarms on a
  node a second case was about, and the agent, told only of its own, called them a transient.
